#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""采集 7 个来源的最新公开信息，生成静态 H5 使用的 data/items.json。

原则：
1. 不再按“文旅”关键词过滤，官网栏目里的最新内容全部保留；
2. 支持列表页翻页，尽量覆盖最近 30 天；
3. 官网挂出的微信公众号原文链接一并收录；
4. 按“标题 + 日期”去重，保留官方网站或官方公众号链接；
5. 只保留标题、日期、来源和链接，不转载正文。
"""
from __future__ import annotations

import json
import os
import re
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
    ("冰雪", ["冰雪", "雪季", "滑雪", "雾凇", "雪场", "冰雪节"]),
    ("文旅", ["文旅", "旅游", "文化", "景区", "非遗", "博物馆", "演出", "艺术", "节庆", "展览", "展会", "艺术节", "文化节"]),
    ("产业", ["产业", "招商", "项目", "企业", "经济", "投资", "消费", "开放", "合作", "签约"]),
    ("政策", ["政策", "条例", "办法", "规划", "通知", "公示", "解读", "意见"]),
    ("民生", ["民生", "养老", "就业", "教育", "医疗", "交通", "社区", "服务"]),
]


def log(*args):
    print(*args, flush=True)


def fetch(url: str, attempts: int = 3) -> bytes:
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept-Language": "zh-CN,zh;q=0.9",
                    "Referer": urlparse(url).scheme + "://" + urlparse(url).netloc + "/",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as e:
            last = e
            if i < attempts - 1:
                time.sleep(2 * (i + 1))
    raise last


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def title_key(s: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", s or "")


def normalize_url(url: str) -> str:
    p = urlparse(url)
    if p.netloc == "mp.weixin.qq.com":
        if p.path.startswith("/s/"):
            return urlunparse((p.scheme, p.netloc, p.path, "", "", ""))
        keep = {"__biz", "mid", "idx", "sn"}
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k in keep]
        return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(q), ""))
    drop = {"click_id", "scene", "from", "isappinstalled", "mpshare", "srcid", "share_token"}
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in drop and not k.startswith("utm_")]
    return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(q), ""))


def date_from_url(url: str):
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


def page_count(raw: bytes) -> int:
    text = raw.decode("utf-8", "ignore")
    m = re.search(r"var\s+countPage\s*=\s*(\d+)", text)
    if not m:
        m = re.search(r"createPageHTML\((\d+),\s*0", text)
    if not m:
        return 1
    try:
        return max(1, int(m.group(1)))
    except ValueError:
        return 1


def parse_page(source, page_url: str, raw: bytes, today, max_days: int):
    items = []
    try:
        doc = html.fromstring(raw)
    except Exception as e:
        log(" parse failed", page_url, e)
        return items
    seen_local = set()
    cutoff = today - timedelta(days=max_days)
    for a in doc.xpath("//a[@href]"):
        href = (a.get("href") or "").strip()
        title = clean_text(a.text_content())
        if not href or href.startswith(("javascript:", "#")) or len(title) < 6:
            continue
        full = urljoin(page_url, href)
        if not full.startswith(("http://", "https://")):
            continue
        p = urlparse(full)
        if p.netloc in {"www.jl.gov.cn", "jl.gov.cn"} and "/szfzt/" in p.path:
            continue
        if any(x in full for x in source.get("exclude", [])):
            continue
        inc = source.get("include") or []
        # 官网列表里挂出的微信公众号原文链接也要保留
        if inc and not any(x in full for x in inc) and p.netloc != "mp.weixin.qq.com":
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
        if dd > today or dd < cutoff:
            continue
        seen_local.add(full)
        tags = tags_for(title, source["id"])
        if p.netloc == "mp.weixin.qq.com" and "公众号" not in tags:
            tags.append("公众号")
        items.append({
            "title": title,
            "url": normalize_url(full),
            "date": d,
            "source": source["id"],
            "tags": tags,
        })
    return items


def parse_list(source, list_url: str, today, max_days: int, max_pages: int):
    try:
        raw = fetch(list_url)
    except Exception as e:
        log(" fetch failed", list_url, e)
        return []
    items = parse_page(source, list_url, raw, today, max_days)
    pages = min(page_count(raw), max_pages)
    for i in range(1, pages):
        page_url = urljoin(list_url, f"index_{i}.html")
        try:
            raw2 = fetch(page_url)
        except Exception as e:
            log(" page failed", page_url, e)
            break
        rows = parse_page(source, page_url, raw2, today, max_days)
        if not rows:
            break
        items.extend(rows)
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
    for it in items:
        it["is_top"] = False
    cutoff = today - timedelta(days=7)
    candidates = []
    for it in items:
        try:
            dd = date.fromisoformat(it["date"])
        except Exception:
            continue
        if dd < cutoff:
            continue
        candidates.append(it)
    candidates.sort(key=lambda x: x["date"], reverse=True)
    chosen = []
    counts = {}
    for it in candidates:
        sid = it["source"]
        if counts.get(sid, 0) >= 1:
            continue
        chosen.append(it)
        counts[sid] = 1
        if len(chosen) >= 6:
            break
    if len(chosen) < 6:
        for it in candidates:
            if it in chosen:
                continue
            chosen.append(it)
            if len(chosen) >= 6:
                break
    for it in chosen:
        it["is_top"] = True


def main():
    tz = ZoneInfo("Asia/Shanghai")
    now = datetime.now(tz)
    today = now.date()
    with open(SOURCES_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    max_days = int(cfg.get("max_days", 30))
    max_per_source = int(cfg.get("max_items_per_source", 250))
    max_total = int(cfg.get("max_total", 1200))
    global_max_pages = int(cfg.get("max_pages", 4))
    sources = cfg["sources"]
    source_ids = {s["id"]: s for s in sources}

    previous = load_previous()
    all_items = {}
    # 保留历史，避免某个来源临时失败时页面空白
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
        key = (title_key(it.get("title", "")), d)
        if key not in all_items:
            all_items[key] = it
    before = len(all_items)

    for s in sources:
        new_count = 0
        max_pages = int(s.get("max_pages", global_max_pages))
        for u in s.get("list_urls", []):
            rows = parse_list(s, u, today, max_days, max_pages)
            for it in rows:
                key = (title_key(it["title"]), it["date"])
                if key in all_items:
                    # 已有条目以最新抓取到的标题/链接为准
                    all_items[key].update(it)
                    continue
                all_items[key] = it
                new_count += 1
        log(f"{s['name']}: new {new_count}")

    # 人工补录（公众号独有、官网未同步的内容）
    for it in load_manual():
        if not it.get("title") or not it.get("url"):
            continue
        it.setdefault("source", "youyou")
        it.setdefault("date", today.isoformat())
        it.setdefault("tags", tags_for(it["title"], it.get("source", "")))
        it["_manual"] = True
        key = (title_key(it["title"]), it["date"])
        if key not in all_items:
            all_items[key] = it

    items = list(all_items.values())
    filtered = []
    for it in items:
        sid = it.get("source")
        if sid not in source_ids:
            continue
        try:
            dd = date.fromisoformat(it["date"])
            if dd < today - timedelta(days=max_days) or dd > today:
                continue
        except Exception:
            continue
        it["source_name"] = source_ids[sid]["name"]
        it["source_type"] = source_ids[sid].get("type", "")
        it["source_home"] = source_ids[sid].get("home", "")
        it["tags"] = it.get("tags") or tags_for(it["title"], sid)
        filtered.append(it)

    filtered.sort(key=lambda x: x["date"], reverse=True)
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
    kept.sort(key=lambda x: (x["date"], 1 if x.get("is_top") else 0), reverse=True)

    data = {
        "updated_at": now.isoformat(timespec="minutes"),
        "timezone": "Asia/Shanghai",
        "total": len(kept),
        "today_count": sum(1 for x in kept if x["date"] == today.isoformat()),
        "sources": [
            {k: s.get(k) for k in ("id", "name", "type", "note", "home")}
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
