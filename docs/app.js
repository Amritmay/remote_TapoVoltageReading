(() => {
  "use strict";

  const cfg = Object.assign(
    { title: "Room voltage", deviceLabel: "Tapo smart plug", dataUrl: "data/readings.json",
      nominalVoltage: 230, lowVoltage: 216, highVoltage: 253, refreshMs: 60000 },
    window.SITE_CONFIG || {}
  );
  if (!cfg.dataUrl || cfg.dataUrl === "auto") cfg.dataUrl = autoDataUrl();
  const RANGES = { "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400 };

  function autoDataUrl() {
    const host = location.hostname;
    if (host.endsWith(".github.io")) {
      const user = host.split(".")[0];
      const repo = location.pathname.split("/").filter(Boolean)[0];
      // User/org site (<user>.github.io repo) has no repo segment in the path.
      return `https://raw.githubusercontent.com/${user}/${repo || host}/data/readings.json`;
    }
    return "data/readings.json";
  }
  const $ = (id) => document.getElementById(id);
  const state = { data: null, range: readPref("range", "24h") };
  if (!RANGES[state.range]) state.range = "24h";

  // ---------- small helpers ----------
  function readPref(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (_) { return fallback; }
  }
  function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch (_) { /* storage unavailable */ }
  }
  const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
  const dayFmt = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short" });
  const fullFmt = new Intl.DateTimeFormat(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
  const fmt = (v, d = 1) => (v == null || !isFinite(v) ? "–" : v.toFixed(d));
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const nowSec = () => Date.now() / 1000;
  function ago(sec) {
    const s = Math.max(0, Math.round(nowSec() - sec));
    if (s < 90) return "just now";
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400 * 2) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} days ago`;
  }
  function shortTime(t, span) {
    return span > 2 * 86400 ? `${dayFmt.format(t * 1000)}, ${timeFmt.format(t * 1000)}` : timeFmt.format(t * 1000);
  }

  // ---------- data ----------
  function normalize(json) {
    const f = json.fields || ["t", "voltage", "current", "power"];
    const iT = f.indexOf("t"), iV = f.indexOf("voltage"), iA = f.indexOf("current"), iW = f.indexOf("power");
    let rows = (json.rows || []).map((r) => ({
      t: r[iT], v: iV >= 0 ? r[iV] : null, a: iA >= 0 ? r[iA] : null, w: iW >= 0 ? r[iW] : null,
    })).filter((r) => typeof r.t === "number").sort((x, y) => x.t - y.t);
    // Sample data is shifted so it always ends "now" for previews.
    if (json.sample && rows.length) {
      const shift = Math.floor(nowSec()) - rows[rows.length - 1].t;
      rows = rows.map((r) => ({ ...r, t: r.t + shift }));
    }
    const last = rows[rows.length - 1];
    return {
      rows,
      sample: !!json.sample,
      interval: json.interval_s || 300,
      updated: json.sample ? (last ? last.t : null) : json.updated || (last ? last.t : null),
    };
  }

  async function load() {
    document.querySelectorAll(".chart").forEach((c) => c.classList.add("loading"));
    try {
      const sep = cfg.dataUrl.includes("?") ? "&" : "?";
      const res = await fetch(`${cfg.dataUrl}${sep}v=${Math.floor(Date.now() / 60000)}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = normalize(await res.json());
      $("error").hidden = true;
    } catch (err) {
      if (!state.data) {
        $("error").hidden = false;
        $("error").textContent = `Couldn't load readings (${err.message}). Retrying every minute.`;
      }
    } finally {
      document.querySelectorAll(".chart").forEach((c) => c.classList.remove("loading"));
      render();
    }
  }

  // ---------- page rendering ----------
  function render() {
    const d = state.data;
    if (!d) return;
    const span = RANGES[state.range];
    const xEnd = nowSec();
    const xStart = xEnd - span;
    const rows = d.rows.filter((r) => r.t >= xStart);
    const last = d.rows[d.rows.length - 1];
    const stale = !last || xEnd - last.t > Math.max(3 * d.interval, 900);

    // Header
    const upd = $("updated");
    upd.textContent = d.updated ? `updated ${ago(d.updated)}` : "no readings yet";
    if (d.sample) {
      const b = document.createElement("span");
      b.className = "sample-badge";
      b.textContent = "Sample data";
      upd.appendChild(b);
    }
    const live = $("live");
    live.hidden = !last;
    live.classList.toggle("stale", stale);
    live.lastChild.textContent = stale ? "Offline" : "Live";

    // Hero + status
    const v = last ? last.v : null;
    $("now-v").textContent = fmt(v);
    const st = $("status");
    st.hidden = v == null;
    if (v != null) {
      let cls = "good", text = "Within normal range";
      if (stale) { cls = "stale"; text = `No reading since ${shortTime(last.t, 3 * 86400)}`; }
      else if (v < cfg.lowVoltage) { cls = "low"; text = `Low — below ${cfg.lowVoltage} V`; }
      else if (v > cfg.highVoltage) { cls = "high"; text = `High — above ${cfg.highVoltage} V`; }
      st.className = `status ${cls}`;
      st.textContent = text;
    }

    // Range stats
    const vs = rows.filter((r) => r.v != null);
    if (vs.length) {
      let mn = vs[0], mx = vs[0], sum = 0;
      for (const r of vs) { if (r.v < mn.v) mn = r; if (r.v > mx.v) mx = r; sum += r.v; }
      $("min-v").textContent = `${fmt(mn.v)} V`;
      $("max-v").textContent = `${fmt(mx.v)} V`;
      $("avg-v").textContent = `${fmt(sum / vs.length)} V`;
      $("min-t").textContent = shortTime(mn.t, span);
      $("max-t").textContent = shortTime(mx.t, span);
      $("avg-n").textContent = `${vs.length.toLocaleString()} reading${vs.length === 1 ? "" : "s"}`;
    } else {
      ["min-v", "max-v", "avg-v"].forEach((id) => ($(id).textContent = "–"));
      ["min-t", "max-t", "avg-n"].forEach((id) => ($(id).textContent = ""));
    }
    $("nominal-note").textContent =
      `Nominal ${cfg.nominalVoltage} V · normal ${cfg.lowVoltage}–${cfg.highVoltage} V`;

    // Charts
    const gap = d.interval * 2.5;
    drawChart($("chart-voltage"), rows, {
      key: "v", unit: "V", decimals: 1, color: "--accent", wash: null,
      ref: cfg.nominalVoltage, xStart, xEnd, span, gap,
    });
    const hasPower = d.rows.some((r) => r.w != null);
    $("card-power").hidden = !hasPower;
    if (hasPower) {
      drawChart($("chart-power"), rows, {
        key: "w", unit: "W", decimals: 0, color: "--power", wash: "--power-wash",
        zero: true, xStart, xEnd, span, gap,
      });
    }

    renderTable(rows);
  }

  function renderTable(rows) {
    const body = $("rows");
    const LIMIT = 500;
    const list = rows.slice(-LIMIT).reverse();
    const frag = document.createDocumentFragment();
    for (const r of list) {
      const tr = document.createElement("tr");
      [fullFmt.format(r.t * 1000), fmt(r.v, 1), fmt(r.a, 3), fmt(r.w, 1)].forEach((txt) => {
        const td = document.createElement("td");
        td.textContent = txt;
        tr.appendChild(td);
      });
      frag.appendChild(tr);
    }
    body.replaceChildren(frag);
    $("table-note").textContent = rows.length > LIMIT
      ? `Showing the latest ${LIMIT} of ${rows.length.toLocaleString()} readings in this range.`
      : `${rows.length.toLocaleString()} readings in this range.`;
  }

  // ---------- chart ----------
  function niceTicks(min, max, count) {
    const raw = (max - min) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let t = lo; t <= hi + step * 1e-6; t += step) ticks.push(+t.toFixed(6));
    return { ticks, lo, hi };
  }

  function timeTicks(x0, x1, width) {
    const H = 3600, D = 86400;
    const steps = [H, 2 * H, 3 * H, 6 * H, 12 * H, D, 2 * D, 7 * D];
    const maxCount = Math.max(2, Math.floor(width / 84));
    const step = steps.find((s) => (x1 - x0) / s <= maxCount) || 7 * D;
    const off = -new Date().getTimezoneOffset() * 60; // align to local midnight
    const ticks = [];
    for (let t = Math.ceil((x0 + off) / step) * step - off; t <= x1; t += step) {
      const isMidnight = (t + off) % D === 0;
      ticks.push({ t, label: step >= D || isMidnight ? dayFmt.format(t * 1000) : timeFmt.format(t * 1000) });
    }
    return ticks;
  }

  function drawChart(el, rows, o) {
    const W = el.clientWidth, H = el.clientHeight;
    const m = { top: 14, right: 58, bottom: 26, left: 44 };
    const iw = Math.max(10, W - m.left - m.right), ih = Math.max(10, H - m.top - m.bottom);
    const pts = rows.filter((r) => r[o.key] != null);
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("role", "img");
    svg.setAttribute("tabindex", "0");
    const mk = (tag, attrs, parent = svg) => {
      const n = document.createElementNS(NS, tag);
      for (const k in attrs) n.setAttribute(k, attrs[k]);
      parent.appendChild(n);
      return n;
    };

    if (!pts.length) {
      mk("text", { x: W / 2, y: H / 2, "text-anchor": "middle", class: "empty" }).textContent =
        "No readings in this time range";
      el.replaceChildren(svg);
      return;
    }

    // Domains
    let lo = Infinity, hi = -Infinity;
    for (const r of pts) { lo = Math.min(lo, r[o.key]); hi = Math.max(hi, r[o.key]); }
    if (o.ref != null && o.ref > lo - 25 && o.ref < hi + 25) { lo = Math.min(lo, o.ref); hi = Math.max(hi, o.ref); }
    if (o.zero) lo = 0;
    const pad = Math.max((hi - lo) * 0.12, o.zero ? 1 : 1);
    const yt = niceTicks(o.zero ? 0 : lo - pad, hi + pad, Math.max(3, Math.floor(ih / 48)));
    const y0 = yt.lo, y1 = yt.hi;
    const sx = (t) => m.left + ((t - o.xStart) / (o.xEnd - o.xStart)) * iw;
    const sy = (v) => m.top + ih - ((v - y0) / (y1 - y0)) * ih;
    const color = css(o.color);

    // Grid + y labels
    const g = mk("g", {});
    for (const t of yt.ticks) {
      const y = sy(t);
      mk("line", { x1: m.left, x2: m.left + iw, y1: y, y2: y, stroke: css("--grid"), "stroke-width": 1, "shape-rendering": "crispEdges" }, g);
      mk("text", { x: m.left - 8, y: y + 4, "text-anchor": "end" }, g).textContent = t.toLocaleString();
    }
    mk("line", { x1: m.left, x2: m.left + iw, y1: m.top + ih, y2: m.top + ih, stroke: css("--axis"), "stroke-width": 1, "shape-rendering": "crispEdges" }, g);
    for (const tk of timeTicks(o.xStart, o.xEnd, iw)) {
      const x = sx(tk.t);
      if (x < m.left + 12 || x > m.left + iw - 12) continue;
      mk("text", { x, y: m.top + ih + 18, "text-anchor": "middle" }, g).textContent = tk.label;
    }

    // Nominal reference line
    if (o.ref != null && o.ref >= y0 && o.ref <= y1) {
      const y = sy(o.ref);
      mk("line", { x1: m.left, x2: m.left + iw, y1: y, y2: y, stroke: css("--axis"), "stroke-width": 1 }, g);
    }

    // Line, broken into segments wherever readings are missing
    const segs = [];
    let cur = [];
    pts.forEach((r, i) => {
      if (i && r.t - pts[i - 1].t > o.gap) { segs.push(cur); cur = []; }
      cur.push(r);
    });
    segs.push(cur);
    for (const s of segs) {
      const line = s.map((r, i) => `${i ? "L" : "M"}${sx(r.t).toFixed(1)},${sy(r[o.key]).toFixed(1)}`).join("");
      if (o.wash && s.length > 1) {
        const base = sy(y0).toFixed(1);
        mk("path", { d: `${line}L${sx(s[s.length - 1].t).toFixed(1)},${base}L${sx(s[0].t).toFixed(1)},${base}Z`, fill: css(o.wash) });
      }
      if (s.length === 1) {
        mk("circle", { cx: sx(s[0].t), cy: sy(s[0][o.key]), r: 1.5, fill: color });
      } else {
        mk("path", { d: line, fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" });
      }
    }

    // End dot + value label
    const last = pts[pts.length - 1];
    mk("circle", { cx: sx(last.t), cy: sy(last[o.key]), r: 4, fill: color, stroke: css("--surface"), "stroke-width": 2 });
    mk("text", { x: sx(last.t) + 9, y: sy(last[o.key]) + 4, class: "end-label" }).textContent =
      `${fmt(last[o.key], o.decimals)} ${o.unit}`;

    // Hover / keyboard layer
    const hover = mk("g", { visibility: "hidden" });
    const cross = mk("line", { y1: m.top, y2: m.top + ih, stroke: css("--axis"), "stroke-width": 1 }, hover);
    const dot = mk("circle", { r: 4, fill: color, stroke: css("--surface"), "stroke-width": 2 }, hover);
    const hit = mk("rect", { x: m.left, y: 0, width: iw, height: H, fill: "transparent" });
    svg.setAttribute("aria-label",
      `${o.unit === "V" ? "Voltage" : "Power"} chart, ${pts.length} readings, latest ${fmt(last[o.key], o.decimals)} ${o.unit}. Use arrow keys to step through readings.`);

    let idx = pts.length - 1;
    const nearest = (t) => {
      let a = 0, b = pts.length - 1;
      while (b - a > 1) { const mid = (a + b) >> 1; if (pts[mid].t < t) a = mid; else b = mid; }
      return Math.abs(pts[a].t - t) <= Math.abs(pts[b].t - t) ? a : b;
    };
    const show = (i, clientX, clientY) => {
      idx = Math.max(0, Math.min(pts.length - 1, i));
      const r = pts[idx];
      const x = sx(r.t), y = sy(r[o.key]);
      cross.setAttribute("x1", x); cross.setAttribute("x2", x);
      dot.setAttribute("cx", x); dot.setAttribute("cy", y);
      hover.setAttribute("visibility", "visible");
      const box = svg.getBoundingClientRect();
      const scale = box.width / W;
      showTooltip(r, o, clientX ?? box.left + x * scale, clientY ?? box.top + y * scale);
    };
    const hide = () => { hover.setAttribute("visibility", "hidden"); hideTooltip(); };
    hit.addEventListener("pointermove", (e) => {
      const box = svg.getBoundingClientRect();
      const x = ((e.clientX - box.left) / box.width) * W;
      const t = o.xStart + ((x - m.left) / iw) * (o.xEnd - o.xStart);
      show(nearest(t), e.clientX, e.clientY);
    });
    hit.addEventListener("pointerleave", hide);
    svg.addEventListener("focus", () => show(idx));
    svg.addEventListener("blur", hide);
    svg.addEventListener("keydown", (e) => {
      const stepBy = { ArrowLeft: -1, ArrowRight: 1, PageUp: -12, PageDown: 12 }[e.key];
      if (stepBy) { e.preventDefault(); show(idx + stepBy); }
      else if (e.key === "Home") { e.preventDefault(); show(0); }
      else if (e.key === "End") { e.preventDefault(); show(pts.length - 1); }
      else if (e.key === "Escape") hide();
    });

    el.replaceChildren(svg);
  }

  // ---------- tooltip ----------
  const tip = $("tooltip");
  function showTooltip(r, o, cx, cy) {
    tip.replaceChildren();
    const time = document.createElement("div");
    time.className = "tt-time";
    time.textContent = fullFmt.format(r.t * 1000);
    tip.appendChild(time);
    const series = [
      { val: r.v, unit: "V", name: "voltage", d: 1, color: css("--accent") },
      { val: r.w, unit: "W", name: "power", d: 1, color: css("--power") },
      { val: r.a, unit: "A", name: "current", d: 3, color: css("--ink-2") },
    ].filter((s) => s.val != null);
    // The hovered chart's own series goes first.
    series.sort((a, b) => (b.unit === o.unit) - (a.unit === o.unit));
    for (const s of series) {
      const row = document.createElement("div");
      row.className = "tt-row";
      const key = document.createElement("span");
      key.className = "tt-key";
      key.style.background = s.color;
      const val = document.createElement("span");
      val.className = "tt-val";
      val.textContent = `${fmt(s.val, s.d)} ${s.unit}`;
      const name = document.createElement("span");
      name.className = "tt-name";
      name.textContent = s.name;
      row.append(key, val, name);
      tip.appendChild(row);
    }
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let left = cx + 14, top = cy - h - 12;
    if (left + w > window.innerWidth - 8) left = cx - w - 14;
    if (top < 8) top = cy + 16;
    tip.style.left = `${Math.max(8, left)}px`;
    tip.style.top = `${top}px`;
  }
  function hideTooltip() { tip.hidden = true; }

  // ---------- wiring ----------
  document.title = cfg.title;
  $("title").textContent = cfg.title;
  $("device").textContent = cfg.deviceLabel;

  const buttons = document.querySelectorAll(".filters button");
  const syncButtons = () => buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.range === state.range)));
  buttons.forEach((b) => b.addEventListener("click", () => {
    state.range = b.dataset.range;
    writePref("range", state.range);
    syncButtons();
    render();
  }));
  syncButtons();

  let raf = 0, lastWidth = 0;
  new ResizeObserver((entries) => {
    const w = Math.round(entries[0].contentRect.width);
    if (w === lastWidth) return; // only re-draw when the width changes
    lastWidth = w;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(render);
  })
    .observe(document.querySelector(".wrap"));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
  window.addEventListener("scroll", hideTooltip, { passive: true });

  load();
  setInterval(load, cfg.refreshMs);
})();
