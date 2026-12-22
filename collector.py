#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日采集吉林文旅相关公开信息，生成静态 H5 使用的 data/items.json。

只抓取政府/单位官网公开页面，保留原文链接，不转载全文。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from urllib.parse import urljoin, urlparse, urlunparse, parse_qsl, urlencode
from zoneinfo import ZoneInfo

from lxml import html

BASE = os.path.dirname(os.path.abspath(__file__))
SOURCES_PATH = os.path.join(BASE, "sources.json")
DATA_PATH = os.path.join(BASE, "data", "items.json")
MANUAL_PATH = os.path.join(BASE, "data", "manual.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

TAG_RULES = [
    ("大冬会", ["大冬会", "世界大学生冬季运动会", "大冬"]),
    ("冰雪", ["冰雪", "雪季", "滑雪", "雾凇", "雪场", "雪"]),
    ("文旅", ["文旅", "旅游", "文化", "景区", "非遗", "博物馆", "演出", "艺术", "节", "展"]),
    ("产业", ["产业", "招商", "项目", "企业", "经济", "投资", "消费", "开放", "合作", "签约"]),
    ("政策", ["政策", "条例", "办法", "规划", "通知", "公示", "解读", "意见"]),
    ("民生", ["民生", "养老", "就业", "教育", "医疗", "交通", "社区", "服务"]),
]

TOP_KEYWORDS = {
    "大冬会": 6, "冰雪": 4, "文旅": 4, "旅游": 3, "消费": 3, "招商": 3,
    "项目": 2, "产业": 2, "政策": 2, "活动": 2, "开幕": 2, "启动": 2,
    "签约": 2, "合作": 2, "开放": 2, "文化": 2, "会议": 1, "调研": 1,
    "民生": 1,
}

TOP_BAD = [
    "招聘", "公示", "公告", "补贴", "执法", "处罚", "名单", "年度报表",
    "招标", "采购", "中标", "任免", "巡视", "审计", "统计", "公示",
]


def log(*args):
    print(*args, flush=True)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def title_key(s: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", s or "")


def normalize_url(url: str) -> str:
    p = urlparse(url)
    if p.netloc == "mp.weixin.qq.com":
        # 公众号文章只保留路径和必要参数，去掉 click_id 等追踪参数
        if p.path.startswith("/s/"):
            return urlunparse((p.scheme, p.netloc, p.path, "", "", ""))
        keep = {"__biz", "mid", "idx", "sn"}
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k in keep]
        return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(q), ""))
    drop = {"click_id", "scene", "from", "isappinstalled", "mpshare", "srcid", "share_token"}
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in drop and not k.startswith("utm_")]
    return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(q), ""))


def date_from_url(url: str):
    # 常见政府网站：/202612/t20261221_xxxx.html 或 /20261221/...
    m = re.search(r"/(20\d{2})(\d{2})/t(20\d{2})(\d{2})(\d{2})_", url)
    if m:
        return f"{m.group(3)}-{m.group(4)}-{m.group(5)}"
    m = re.search(r"/(20\d{2})(\d{2})(\d{2})/", url)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def date_from_text(text: str):
    m = re.search(r"(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})", text or "")
    if m:
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return f"{y:04d}-{mo:02d}-{d:02d}"
        except ValueError:
            return None
    return None


def date_from_context(a, url: str):
    d = date_from_url(url)
    if d:
        return d
    d = date_from_text(clean_text(a.text_content()))
    if d:
        return d
    p = a.getparent()
    for _ in range(3):
        if p is None:
            break
        d = date_from_text(clean_text(p.text_content()))
        if d:
            return d
        p = p.getparent()
    return None


def tags_for(title: str, source_id: str):
    tags = []
    for tag, words in TAG_RULES:
        if any(w in title for w in words):
            tags.append(tag)
    if source_id == "jlwh" and "政策" not in tags:
        tags.append("政策")
    return tags


def relevant(title: str, source):
    inc = source.get("keywords") or []
    exc = source.get("exclude_keywords") or []
    if any(w in title for w in exc):
        return False
    if inc and not any(w in title for w in inc):
        return False
    return True


def parse_list(source, list_url, today):
    items = []
    try:
        raw = fetch(list_url)
        doc = html.fromstring(raw)
    except Exception as e:
        log(" fetch failed", list_url, e)
        return items
    seen_local = set()
    for a in doc.xpath("//a[@href]"):
        href = (a.get("href") or "").strip()
        title = clean_text(a.text_content())
        if not href or href.startswith(("javascript:", "#")) or len(title) < 6:
            continue
        full = urljoin(list_url, href)
        if not full.startswith(("http://", "https://")):
            continue
        p = urlparse(full)
        if p.netloc in {"www.jl.gov.cn", "jl.gov.cn"} and "/szfzt/" in p.path:
            continue
        if any(x in full for x in source.get("exclude", [])):
            continue
        inc = source.get("include") or []
        if inc and not any(x in full for x in inc):
            continue
        if full in seen_local:
            continue
        d = date_from_context(a, full)
        if not d:
            continue
        try:
            dd = date.fromisoformat(d)
        except ValueError:
            continue
        if dd > today or dd < today - timedelta(days=60):
            continue
        if not relevant(title, source):
            continue
        seen_local.add(full)
        items.append({
            "title": title,
            "url": normalize_url(full),
            "date": d,
            "source": source["id"],
            "tags": tags_for(title, source["id"]),
        })
    return items


def load_previous():
    if not os.path.exists(DATA_PATH):
        return []
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("items", []) if isinstance(data, dict) else data
    except Exception as e:
        log(" load previous failed", e)
        return []


def load_manual():
    if not os.path.exists(MANUAL_PATH):
        return []
    try:
        with open(MANUAL_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        log(" load manual failed", e)
        return []


def compute_top(items, today):
    recent = []
    for it in items:
        try:
            dd = date.fromisoformat(it["date"])
        except Exception:
            continue
        if dd < today - timedelta(days=7):
            continue
        if any(w in it["title"] for w in TOP_BAD):
            continue
        score = 0
        for w, v in TOP_KEYWORDS.items():
            if w in it["title"]:
                score += v
        age = (today - dd).days
        score += max(0, 4 - age)
        # 来源权重由调用方补入，默认 1.0
        score *= float(it.get("_top_weight", 1.0))
        recent.append((score, it))
    recent.sort(key=lambda x: (x[0], x[1]["date"]), reverse=True)
    chosen = []
    counts = {}
    for score, it in recent:
        sid = it["source"]
        if counts.get(sid, 0) >= 2:
            continue
        chosen.append(it)
        counts[sid] = counts.get(sid, 0) + 1
        if len(chosen) >= 6:
            break
    for it in items:
        it["is_top"] = False
    for it in chosen:
        it["is_top"] = True


def main():
    tz = ZoneInfo("Asia/Shanghai")
    now = datetime.now(tz)
    today = now.date()
    with open(SOURCES_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    max_days = int(cfg.get("max_days", 45))
    max_per_source = int(cfg.get("max_items_per_source", 50))
    max_total = int(cfg.get("max_total", 300))
    sources = cfg["sources"]
    source_ids = {s["id"]: s for s in sources}

    previous = load_previous()
    all_items = {}
    # 先保留历史，避免某天抓取失败时看板空白
    for it in previous:
        if not isinstance(it, dict) or not it.get("url"):
            continue
        d = it.get("date")
        if not d:
            continue
        try:
            if date.fromisoformat(d) < today - timedelta(days=max_days):
                continue
        except Exception:
            continue
        all_items[(it.get("source"), title_key(it.get("title", "")))] = it
    before = len(all_items)

    for s in sources:
        new_count = 0
        for u in s.get("list_urls", []):
            rows = parse_list(s, u, today)
            for it in rows:
                key = (s["id"], title_key(it["title"]))
                if key in all_items:
                    # 更新已有条目的日期/标签/URL
                    all_items[key].update(it)
                    continue
                it["_top_weight"] = s.get("top_weight", 1.0)
                all_items[key] = it
                new_count += 1
        log(f"{s['name']}: new {new_count}")

    # 手动补录（公众号独有、官网未同步的内容）
    for it in load_manual():
        if not it.get("title") or not it.get("url"):
            continue
        it.setdefault("source", "youyou")
        it.setdefault("date", today.isoformat())
        it.setdefault("tags", tags_for(it["title"], it.get("source", "")))
        it["_manual"] = True
        key = (it.get("source"), title_key(it["title"]))
        if key not in all_items:
            all_items[key] = it

    items = list(all_items.values())
    # 只保留配置内来源，并截止到有效日期
    filtered = []
    for it in items:
        sid = it.get("source")
        if sid not in source_ids:
            continue
        try:
            if date.fromisoformat(it["date"]) < today - timedelta(days=max_days):
                continue
            if date.fromisoformat(it["date"]) > today:
                continue
        except Exception:
            continue
        it["source_name"] = source_ids[sid]["name"]
        it["source_type"] = source_ids[sid].get("type", "")
        it["source_home"] = source_ids[sid].get("home", "")
        it["_top_weight"] = source_ids[sid].get("top_weight", 1.0)
        it["tags"] = it.get("tags") or tags_for(it["title"], sid)
        filtered.append(it)

    # 每来源限量，按日期倒序
    filtered.sort(key=lambda x: (x["date"], x.get("source", "")), reverse=True)
    kept = []
    counts = {}
    for it in filtered:
        sid = it.get("source")
        if counts.get(sid, 0) >= max_per_source:
            continue
        kept.append(it)
        counts[sid] = counts.get(sid, 0) + 1
        if len(kept) >= max_total:
            break

    compute_top(kept, today)
    for it in kept:
        it.pop("_top_weight", None)
    kept.sort(key=lambda x: (x["date"], 1 if x.get("is_top") else 0), reverse=True)

    data = {
        "updated_at": now.isoformat(timespec="minutes"),
        "timezone": "Asia/Shanghai",
        "total": len(kept),
        "today_count": sum(1 for x in kept if x["date"] == today.isoformat()),
        "sources": [
            {k: s.get(k) for k in ("id", "name", "type", "note", "home", "top_weight")}
            for s in sources
        ],
        "items": kept,
    }
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log(f"before {before} total {len(kept)} today {data['today_count']} updated {data['updated_at']}")


if __name__ == "__main__":
    main()
