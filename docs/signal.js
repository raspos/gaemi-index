/* GAEMI SIGNAL — 공통 스크립트: 서식, 내비, 테마, SVG 차트 */
(function () {
  const G = (window.GS = {});
  const $ = (s, el = document) => el.querySelector(s);
  G.$ = $;
  G.esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  G.pct = (x, d = 2, sign = true) => (x == null || !isFinite(x) ? "–" : (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%");
  G.pp = (x, d = 2) => (x == null || !isFinite(x) ? "–" : (x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%p");
  G.num = (x, d = 0) => (x == null || !isFinite(x) ? "–" : Number(x).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: d }));
  G.won = (x) => {
    if (x == null || !isFinite(x)) return "–";
    const a = Math.abs(x), s = x < 0 ? "−" : "";
    if (a >= 1e12) return s + (a / 1e12).toFixed(1) + "조";
    if (a >= 1e8) return s + Math.round(a / 1e8).toLocaleString("ko-KR") + "억";
    return s + Math.round(a / 1e4).toLocaleString("ko-KR") + "만";
  };
  G.cls = (x) => (x == null ? "mut" : x > 0 ? "pos" : x < 0 ? "neg" : "mut");
  G.sig = (t) => t != null && Math.abs(t) >= 1.96;
  G.tstar = (t) => (t == null ? "" : Math.abs(t) >= 2.58 ? "**" : Math.abs(t) >= 1.96 ? "*" : "");
  G.pill = (v) => {
    const m = { "하락 위험": "risk", "상대 우위": "edge", "신호 없음": "none", "판단 유보": "hold" };
    return `<span class="pill ${m[v] || "none"}">${G.esc(v || "–")}</span>`;
  };

  // 테마
  const saved = localStorage.getItem("gs-theme");
  if (saved) document.documentElement.setAttribute("data-theme", saved);
  else if (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches) document.documentElement.setAttribute("data-theme", "dark");
  G.css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

  // 내비
  G.nav = function (active) {
    const tabs = [
      ["index.html", "오늘의 신호", "home"], ["lab.html", "SIGNAL LAB", "lab"], ["war.html", "GAEMI WAR", "war"],
      ["trap.html", "GAEMI TRAP", "trap"], ["stories.html", "데이터 스토리", "stories"], ["gaemi50.html", "GAEMI 50 지수", "g50"],
      ["method.html", "방법론", "method"],
    ];
    const html = `
    <nav class="svc" aria-label="DataBrew 서비스 전환">
      <span class="svc-l">DataBrew</span>
      <a href="https://databrew.co.kr/" rel="noopener">허브 ↗</a>
      <a class="on" href="./">개미 지수 · GAEMI SIGNAL</a>
      <a href="https://bokwatch.pages.dev/" rel="noopener">BOK워치 ↗</a>
      <a href="https://raspos.github.io/fx-odds/" rel="noopener">FX워치 ↗</a>
    </nav>
    <div class="nav"><div class="wrap">
      <a class="brand" href="./"><img src="logo.svg" alt="" width="26" height="26"/><span>개미 지수 <small>GAEMI SIGNAL</small></span></a>
      ${tabs.map(([h, l, k]) => `<a class="tab ${k === active ? "on" : ""}" href="${h}" ${k === active ? 'aria-current="page"' : ""}>${l}</a>`).join("")}
      <span class="sp"></span><button type="button" id="gsTheme" aria-label="화면 테마 전환">테마</button>
    </div></div>`;
    document.body.insertAdjacentHTML("afterbegin", html);
    $("#gsTheme").onclick = () => {
      const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", cur);
      localStorage.setItem("gs-theme", cur);
      if (G.rerender) G.rerender();
    };
  };
  G.footer = function () {
    const R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY;
    document.body.insertAdjacentHTML("beforeend", `<footer class="ft"><div class="wrap">
      <div>데이터: 네이버 증권 투자자별 매매동향(KRX·NXT), FinanceData/marcap(KRX 일별 시세·시가총액), FinanceDataReader(업종·지수).
      분석 기간 ${R ? R.sample.start + " ~ " + R.sample.end_signal : "–"}${T ? " · 오늘 신호 기준일 " + T.as_of : ""}.</div>
      <div style="margin-top:6px">투자 권유가 아닙니다. 과거 통계는 미래 수익을 보장하지 않습니다. · <a href="method.html">방법론·출처·한계</a> · <a href="https://github.com/raspos/gaemi-index" rel="noopener">GitHub</a> · DataBrew</div>
    </div></footer>`);
  };

  // 툴팁
  let tip;
  G.tip = function (e, html) {
    if (!tip) { tip = document.createElement("div"); tip.className = "tip"; document.body.appendChild(tip); }
    if (!html) { tip.style.display = "none"; return; }
    tip.innerHTML = html; tip.style.display = "block";
    const x = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 12, innerHeight - tip.offsetHeight - 8);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  };
  function bindTips(svg) {
    svg.querySelectorAll("[data-tip]").forEach((n) => {
      n.addEventListener("pointermove", (e) => G.tip(e, n.getAttribute("data-tip")));
      n.addEventListener("pointerleave", () => G.tip(null));
    });
  }
  const NS = (w, h) => `<svg viewBox="0 0 ${w} ${h}" role="img" xmlns="http://www.w3.org/2000/svg">`;
  function niceTicks(lo, hi, n = 5) {
    const span = hi - lo || 1, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag;
    const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-12; v += step) out.push(+v.toFixed(12));
    return out;
  }
  G.niceTicks = niceTicks;

  /* 막대: items [{label, value, lo, hi, color, tip}] */
  G.bars = function (el, items, o = {}) {
    const W = o.w || 640, H = o.h || 260, m = { l: 48, r: 10, t: 14, b: o.rot ? 54 : 30 };
    const vals = items.flatMap((d) => [d.value, d.lo, d.hi]).filter((v) => v != null && isFinite(v));
    let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    if (o.min != null) lo = Math.min(lo, o.min); if (o.max != null) hi = Math.max(hi, o.max);
    const pad = (hi - lo) * 0.08 || 0.001; lo -= lo < 0 ? pad : 0; hi += pad;
    const iw = W - m.l - m.r, ih = H - m.t - m.b, bw = iw / items.length;
    const y = (v) => m.t + ih - ((v - lo) / (hi - lo)) * ih;
    const base = o.base != null ? o.base : 0;
    let s = NS(W, H) + `<g class="grid">`;
    niceTicks(lo, hi, 5).forEach((t) => { s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${(o.fmt || G.pct)(t, o.td ?? 1)}</text>`; });
    s += `</g>`;
    items.forEach((d, i) => {
      if (d.value == null) return;
      const x = m.l + i * bw + bw * 0.16, w = bw * 0.68, y0 = y(base), y1 = y(d.value);
      const col = d.color || (d.value >= base ? G.css("--up") : G.css("--down"));
      s += `<rect x="${x}" y="${Math.min(y0, y1)}" width="${w}" height="${Math.max(1, Math.abs(y1 - y0))}" fill="${col}" rx="2" data-tip="${G.esc(d.tip || d.label + " " + (o.fmt || G.pct)(d.value, 2))}"/>`;
      if (d.lo != null && d.hi != null) {
        const cx = x + w / 2;
        s += `<line x1="${cx}" x2="${cx}" y1="${y(d.lo)}" y2="${y(d.hi)}" stroke="${G.css("--ink-2")}" stroke-width="1.2"/><line x1="${cx - 4}" x2="${cx + 4}" y1="${y(d.lo)}" y2="${y(d.lo)}" stroke="${G.css("--ink-2")}"/><line x1="${cx - 4}" x2="${cx + 4}" y1="${y(d.hi)}" y2="${y(d.hi)}" stroke="${G.css("--ink-2")}"/>`;
      }
      const lx = m.l + i * bw + bw / 2;
      s += o.rot ? `<text x="${lx}" y="${H - m.b + 12}" text-anchor="end" transform="rotate(-35 ${lx} ${H - m.b + 12})">${G.esc(d.label)}</text>`
        : `<text x="${lx}" y="${H - 10}" text-anchor="middle">${G.esc(d.label)}</text>`;
    });
    s += `<line class="zero" x1="${m.l}" x2="${W - m.r}" y1="${y(base)}" y2="${y(base)}"/></svg>`;
    el.innerHTML = s; bindTips(el.querySelector("svg"));
  };

  /* 묶음 막대: groups [{label, values:[{name,value,color,lo,hi}]}] */
  G.groupBars = function (el, groups, o = {}) {
    const W = o.w || 640, H = o.h || 260, m = { l: 48, r: 10, t: 14, b: 30 };
    const vals = groups.flatMap((g) => g.values.flatMap((v) => [v.value, v.lo, v.hi])).filter((v) => v != null && isFinite(v));
    let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals); const pad = (hi - lo) * 0.08 || 0.001; lo -= lo < 0 ? pad : 0; hi += pad;
    const iw = W - m.l - m.r, ih = H - m.t - m.b, gw = iw / groups.length, k = groups[0].values.length;
    const y = (v) => m.t + ih - ((v - lo) / (hi - lo)) * ih;
    let s = NS(W, H) + `<g class="grid">`;
    niceTicks(lo, hi, 5).forEach((t) => { s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${(o.fmt || G.pct)(t, 1)}</text>`; });
    s += `</g>`;
    groups.forEach((g, i) => {
      const bw = (gw * 0.8) / k;
      g.values.forEach((v, j) => {
        if (v.value == null) return;
        const x = m.l + i * gw + gw * 0.1 + j * bw, y0 = y(0), y1 = y(v.value);
        s += `<rect x="${x + 1}" y="${Math.min(y0, y1)}" width="${bw - 2}" height="${Math.max(1, Math.abs(y1 - y0))}" fill="${v.color}" rx="2" data-tip="${G.esc(g.label + " · " + v.name + " " + (o.fmt || G.pct)(v.value, 2) + (v.t != null ? " (t=" + v.t + ")" : ""))}"/>`;
        if (v.lo != null) { const cx = x + bw / 2; s += `<line x1="${cx}" x2="${cx}" y1="${y(v.lo)}" y2="${y(v.hi)}" stroke="${G.css("--ink-2")}"/>`; }
      });
      s += `<text x="${m.l + i * gw + gw / 2}" y="${H - 10}" text-anchor="middle">${G.esc(g.label)}</text>`;
    });
    s += `<line class="zero" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/></svg>`;
    el.innerHTML = s; bindTips(el.querySelector("svg"));
  };

  /* 선: series [{name,color,points:[[xLabel,y],...]}], x는 공통 인덱스 */
  G.lines = function (el, series, o = {}) {
    const W = o.w || 640, H = o.h || 240, m = { l: 48, r: 12, t: 12, b: 28 };
    const n = Math.max(...series.map((s) => s.points.length));
    const vals = series.flatMap((s) => s.points.map((p) => p[1])).filter((v) => v != null && isFinite(v));
    let lo = o.min ?? Math.min(...vals), hi = o.max ?? Math.max(...vals);
    if (o.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const x = (i) => m.l + (i / Math.max(1, n - 1)) * iw, y = (v) => m.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
    let s = NS(W, H) + `<g class="grid">`;
    niceTicks(lo, hi, 4).forEach((t) => { s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${(o.fmt || ((v) => v))(t)}</text>`; });
    s += `</g>`;
    (o.bands || []).forEach((b) => { s += `<rect x="${m.l}" width="${iw}" y="${y(b[1])}" height="${y(b[0]) - y(b[1])}" fill="${b[2]}" />`; });
    const lab = series[0].points; const step = Math.ceil(n / (o.xt || 6));
    for (let i = 0; i < n; i += step) s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${G.esc(String(lab[i][0]).slice(0, o.xlen || 7))}</text>`;
    series.forEach((se) => {
      const d = se.points.map((p, i) => (p[1] == null ? null : `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`)).filter(Boolean).join(" L");
      s += `<path d="M${d}" fill="none" stroke="${se.color}" stroke-width="${se.w || 1.8}" ${se.dash ? 'stroke-dasharray="4 3"' : ""}/>`;
    });
    if (o.zero) s += `<line class="zero" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
    s += `<rect x="${m.l}" y="${m.t}" width="${iw}" height="${ih}" fill="transparent" class="hov"/></svg>`;
    el.innerHTML = s;
    const svg = el.querySelector("svg"), hov = svg.querySelector(".hov");
    hov.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect(), px = ((e.clientX - r.left) / r.width) * W, i = Math.round(((px - m.l) / iw) * (n - 1));
      if (i < 0 || i >= n) return;
      G.tip(e, `<b>${G.esc(lab[i][0])}</b><br>` + series.map((se) => `${G.esc(se.name)}: ${(o.tfmt || o.fmt || ((v) => v))(se.points[i] ? se.points[i][1] : null)}`).join("<br>"));
    });
    hov.addEventListener("pointerleave", () => G.tip(null));
  };

  /* 반원 게이지 0~100 */
  G.gauge = function (el, v) {
    const W = 220, H = 130, cx = 110, cy = 112, R = 92;
    const a = (p) => Math.PI * (1 - p / 100);
    const pt = (p, r) => [cx + r * Math.cos(a(p)), cy - r * Math.sin(a(p))];
    const arc = (p0, p1, col) => { const [x0, y0] = pt(p0, R), [x1, y1] = pt(p1, R); return `<path d="M${x0},${y0} A${R},${R} 0 0 1 ${x1},${y1}" stroke="${col}" stroke-width="16" fill="none"/>`; };
    let s = NS(W, H);
    s += arc(0, 20, G.css("--up")) + arc(20, 40, "color-mix(in srgb," + G.css("--up") + " 45%, transparent)") + arc(40, 60, G.css("--surface-2")) +
      arc(60, 80, "color-mix(in srgb," + G.css("--down") + " 45%, transparent)") + arc(80, 100, G.css("--down"));
    if (v != null) { const [x, y] = pt(v, R - 30); s += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="${G.css("--ink")}" stroke-width="3" stroke-linecap="round"/><circle cx="${cx}" cy="${cy}" r="5" fill="${G.css("--ink")}"/>`; }
    s += `<text x="${cx}" y="${cy - 26}" text-anchor="middle" style="font-size:30px;font-weight:800;fill:${G.css("--ink")}">${v == null ? "–" : Math.round(v)}</text>`;
    s += `<text x="16" y="${H - 2}" style="font-size:10px">순매도</text><text x="${W - 16}" y="${H - 2}" text-anchor="end" style="font-size:10px">순매수</text></svg>`;
    el.innerHTML = s;
  };

  /* 버블: points [{x,y,r,color,tip}] */
  G.bubble = function (el, pts, o = {}) {
    const W = o.w || 720, H = o.h || 440, m = { l: 64, r: 14, t: 16, b: 38 };
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const xl = Math.min(-0.05, ...xs) * 1.08, xh = Math.max(0.05, ...xs) * 1.08, yl = Math.min(-0.05, ...ys) * 1.08, yh = Math.max(0.05, ...ys) * 1.08;
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const x = (v) => m.l + ((v - xl) / (xh - xl)) * iw, y = (v) => m.t + ih - ((v - yl) / (yh - yl)) * ih;
    const rmax = Math.max(...pts.map((p) => p.r)) || 1;
    let s = NS(W, H) + `<g class="grid">`;
    niceTicks(xl, xh, 6).forEach((t) => { s += `<line y1="${m.t}" y2="${H - m.b}" x1="${x(t)}" x2="${x(t)}"/><text x="${x(t)}" y="${H - m.b + 14}" text-anchor="middle">${G.pct(t, 0)}</text>`; });
    niceTicks(yl, yh, 6).forEach((t) => { s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${G.pct(t, 0)}</text>`; });
    s += `</g><line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${m.t}" y2="${H - m.b}"/><line class="zero" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
    (o.quad || []).forEach((q) => { s += `<text x="${q[0] > 0 ? W - m.r - 8 : m.l + 8}" y="${q[1] > 0 ? m.t + 16 : H - m.b - 8}" text-anchor="${q[0] > 0 ? "end" : "start"}" style="font-size:12px;font-weight:700;fill:${q[3]}">${G.esc(q[2])}</text>`; });
    pts.slice().sort((a, b) => b.r - a.r).forEach((p) => {
      s += `<circle cx="${x(p.x)}" cy="${y(p.y)}" r="${3 + 20 * Math.sqrt(p.r / rmax)}" fill="${p.color}" fill-opacity=".55" stroke="${p.color}" data-tip="${G.esc(p.tip)}"/>`;
    });
    const yc = m.t + ih / 2, ylab = o.yLabel || "개인 순매수 강도 (거래대금 대비)";
    s += `<text x="${W - m.r}" y="${H - 4}" text-anchor="end">직전 5거래일 주가 등락률 →</text><text x="14" y="${yc}" text-anchor="middle" transform="rotate(-90 14 ${yc})">${G.esc(ylab)}</text></svg>`;
    el.innerHTML = s; bindTips(el.querySelector("svg"));
  };

  G.seg = function (el, options, cur, onChange) {
    el.innerHTML = options.map(([v, l]) => `<button type="button" data-v="${v}" class="${v === cur ? "on" : ""}">${l}</button>`).join("");
    el.querySelectorAll("button").forEach((b) => (b.onclick = () => { el.querySelectorAll("button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); onChange(b.dataset.v); }));
  };
})();
