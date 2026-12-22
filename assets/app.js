(() => {
  "use strict";

  const state = {
    source: "all",
    range: 7,
    tag: "all",
    query: "",
    data: null,
  };

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  const pad = (n) => String(n).padStart(2, "0");
  const todayStr = () => {
    const d = new Date();
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  };
  const weekday = (dateStr) => {
    const d = new Date(`${dateStr}T00:00:00`);
    return ["周日", "周一", "周二", "周三", "周四", "周五", "周六"][d.getDay()];
  };
  const dateLong = (dateStr) => {
    const d = new Date(`${dateStr}T00:00:00`);
    return `${d.getMonth() + 1}月${d.getDate()}日`;
  };
  const dateFull = (dateStr) => {
    const d = new Date(`${dateStr}T00:00:00`);
    return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`;
  };
  const sourceMap = () => {
    const m = {};
    (state.data?.sources || []).forEach((s) => { m[s.id] = s; });
    return m;
  };
  const sourceHome = (item) => {
    return item.source_home || sourceMap()[item.source]?.home || "#";
  };
  const startDate = (range) => {
    if (!range) return "";
    const d = new Date(`${todayStr()}T00:00:00`);
    d.setDate(d.getDate() - (range - 1));
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  };
  const inRange = (item) => {
    const min = startDate(state.range);
    return !min || item.date >= min;
  };
  const matches = (item) => {
    if (state.source !== "all" && item.source !== state.source) return false;
    if (!inRange(item)) return false;
    if (state.tag === "重点" && !item.is_top) return false;
    if (state.tag !== "all" && state.tag !== "重点" && !(item.tags || []).includes(state.tag)) return false;
    if (state.query) {
      const q = state.query.toLowerCase();
      const hay = `${item.title} ${item.source_name} ${(item.tags || []).join(" ")}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  };
  const filtered = () => (state.data?.items || []).filter(matches);

  function chip(label, active, onClick, count) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `chip${active ? " active" : ""}`;
    btn.innerHTML = `${esc(label)}${count !== undefined ? `<small>${count}</small>` : ""}`;
    btn.addEventListener("click", onClick);
    return btn;
  }

  function renderChrome() {
    const d = state.data;
    if (!d) return;
    const today = todayStr();
    $("pageDate").textContent = `${dateFull(today)} ${weekday(today)}`;
    $("todayCount").textContent = d.today_count ?? (d.items || []).filter((x) => x.date === today).length;
    $("totalCount").textContent = d.total ?? (d.items || []).length;
    $("sourceCount").textContent = (d.sources || []).length;
    $("updatedAt").textContent = d.updated_at ? `更新时间：${new Date(d.updated_at).toLocaleString("zh-CN", { hour12: false })}` : "更新时间：—";
    const notice = $("staleNotice");
    if (notice) {
      const updated = d.updated_at ? new Date(d.updated_at) : null;
      if (updated && !Number.isNaN(updated.getTime())) {
        const hours = (Date.now() - updated.getTime()) / 3600000;
        if (hours > 12) {
          notice.hidden = false;
          notice.innerHTML = `<strong>数据可能未更新：</strong>最后更新已超过 ${Math.floor(hours)} 小时。自动任务可能因网络或源站异常失败，请联系管理员在 GitHub Actions 手动运行，或检查页面右侧更新时间。`;
        } else {
          notice.hidden = true;
          notice.innerHTML = "";
        }
      } else {
        notice.hidden = true;
        notice.innerHTML = "";
      }
    }
  }

  function renderFilters() {
    const d = state.data;
    if (!d) return;
    const srcCounts = {};
    (d.items || []).forEach((it) => { srcCounts[it.source] = (srcCounts[it.source] || 0) + 1; });

    const sc = $("sourceChips");
    sc.innerHTML = "";
    sc.appendChild(chip("全部", state.source === "all", () => { state.source = "all"; renderNews(); renderFilters(); }, (d.items || []).length));
    (d.sources || []).forEach((s) => {
      sc.appendChild(chip(s.name, state.source === s.id, () => { state.source = s.id; renderNews(); renderFilters(); }, srcCounts[s.id] || 0));
    });

    const rb = $("rangeButtons");
    rb.innerHTML = "";
    [[1, "今日"], [7, "近7日"], [30, "近30日"], [0, "全部"]].forEach(([v, label]) => {
      rb.appendChild(chip(label, state.range === v, () => { state.range = v; renderNews(); renderFilters(); }));
    });

    const tc = $("tagChips");
    tc.innerHTML = "";
    ["all", "重点", "文旅", "冰雪", "大冬会", "产业", "政策", "民生"].forEach((v) => {
      tc.appendChild(chip(v === "all" ? "全部" : v, state.tag === v, () => { state.tag = v; renderNews(); renderFilters(); }));
    });
  }

  function tagHtml(tags) {
    return (tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
  }

  function renderFeatured() {
    const el = $("featured");
    if (!el) return;
    const items = (state.data?.items || []).filter((x) => x.is_top).slice(0, 6);
    if (!items.length) {
      el.innerHTML = `<div class="empty">暂无重点资讯，稍后刷新试试。</div>`;
      return;
    }
    el.innerHTML = items.map((it, i) => `
      <div class="featured-card">
        <span class="rank">${i + 1}</span>
        <a class="title" href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
        <span class="meta">
          <a class="source" href="${esc(sourceHome(it))}" target="_blank" rel="noopener">${esc(it.source_name)}</a>
          <span>${esc(dateLong(it.date))}</span>
          ${it.is_top ? `<span class="badge top">重点</span>` : ""}
        </span>
      </div>
    `).join("");
  }

  function renderNews() {
    const items = filtered();
    const el = $("newsList");
    const rc = $("resultCount");
    if (rc) rc.textContent = `${items.length} 条`;
    if (!el) return;
    if (!items.length) {
      el.innerHTML = `<div class="empty">当前筛选条件下没有资讯。<br>可以切换“全部”或“近7日”，或者点右上角刷新。</div>`;
      return;
    }
    const groups = [];
    const map = new Map();
    items.forEach((it) => {
      if (!map.has(it.date)) {
        map.set(it.date, []);
        groups.push(it.date);
      }
      map.get(it.date).push(it);
    });
    el.innerHTML = groups.map((date) => `
      <div class="date-group">
        <div class="date-head"><span class="dot"></span>${esc(dateLong(date))}<span class="weekday">${esc(weekday(date))}</span></div>
        ${map.get(date).map((it) => `
          <div class="news-card">
            <a class="title" href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
            <span class="meta">
              <a class="source" href="${esc(sourceHome(it))}" target="_blank" rel="noopener">${esc(it.source_name)}</a>
              <span>${esc(it.date)}</span>
              ${it.is_top ? `<span class="badge top">重点</span>` : ""}
              ${it._manual ? `<span class="badge manual">补录</span>` : ""}
              <span class="tags">${tagHtml(it.tags)}</span>
            </span>
          </div>
        `).join("")}
      </div>
    `).join("");
  }

  function renderSourceLinks() {
    const el = $("sourceLinks");
    if (!el) return;
    const sources = state.data?.sources || [];
    el.innerHTML = sources.map((s) => `
      <a class="source-link" href="${esc(s.home)}" target="_blank" rel="noopener">
        <strong>${esc(s.name)}</strong>
        <small>${esc(s.type || "")}${s.note ? ` · ${esc(s.note)}` : ""}</small>
      </a>
    `).join("");
  }

  function render() {
    renderChrome();
    renderFilters();
    renderFeatured();
    renderNews();
    renderSourceLinks();
  }

  function toast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(window.__toastTimer);
    window.__toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise((resolve, reject) => {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy") ? resolve() : reject(new Error("copy failed"));
      } catch (e) {
        reject(e);
      } finally {
        ta.remove();
      }
    });
  }

  function copyBrief() {
    const list = filtered();
    const items = (list.length ? list : (state.data?.items || []).filter((x) => x.is_top)).slice(0, 10);
    if (!items.length) {
      toast("暂无内容可复制");
      return;
    }
    const lines = [`【香港商报吉林办·每日事件】${dateFull(todayStr())}`, ""];
    items.forEach((it, i) => {
      lines.push(`${i + 1}. ${it.title}（${it.source_name}）`);
      lines.push(it.url);
    });
    copyText(lines.join("\n")).then(() => toast("已复制今日简报")).catch(() => toast("复制失败，请手动复制"));
  }

  async function load() {
    try {
      const res = await fetch(`./data/items.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = await res.json();
      render();
    } catch (e) {
      console.error(e);
      const el = $("newsList");
      if (el) {
        el.innerHTML = `<div class="empty">数据加载失败。<br>请检查 data/items.json 是否存在，或稍后刷新。</div>`;
      }
      toast("数据加载失败");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    load();
    $("refreshBtn")?.addEventListener("click", () => { load(); toast("已刷新"); });
    $("copyBtn")?.addEventListener("click", copyBrief);
    $("searchInput")?.addEventListener("input", (e) => {
      state.query = e.target.value.trim();
      renderNews();
    });
    // 页面保持打开时，每 30 分钟自动检查一次新数据
    setInterval(load, 30 * 60 * 1000);
  });
})();
