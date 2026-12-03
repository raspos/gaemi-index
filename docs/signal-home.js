(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY, S = window.SIGNAL_STORIES;
  G.nav("home");
  function render() {
    const P = R.primary, X = R.extra.by_investor, ind20 = X.ind.horizons["20"];
    const rec = ind20.oos.recent_2023_, pre = ind20.eras.pre.spread;
    $("#asof").textContent = `${T ? T.as_of : R.sample.end_signal} 장 마감 기준`;
    const recentSig = G.sig(rec.t);
    const vrd = (S && S.verdict) || (G.sig(P.t) ? (P.spread > 0 ? "순지표" : "역지표") : "구분 없음");
    const ans = vrd === "순지표" ? `아니다. <em>개미가 몰린 종목이 이후 더 올랐다.</em>`
      : vrd === "역지표" ? `그렇다. <em>개미가 몰린 종목은 이후 더 부진했다.</em>` : `<em>뚜렷한 차이가 없었다.</em>`;
    const sub = vrd === "구분 없음" ? "" : recentSig ? "다만 최근엔 그 차이가 크게 줄었다." : "다만 2023년 이후엔 차이가 사라졌다.";
    $("#answer").innerHTML = `<div class="q">2010년 이후 ${G.num(R.sample.eligible_stock_days)}건 검증</div>
      <div class="a">${ans}${sub ? "<br>" + sub : ""}</div>
      <details class="more"><summary>근거</summary><p>개인 순매수 상위 10% − 하위 10%, 이후 20거래일 초과수익 차이: 2010년대 ${G.pp(pre.mean)} → 2023년 이후 ${G.pp(rec.mean)}. <a href="lab.html">SIGNAL LAB</a> · <a href="method.html">방법론</a></p></details>`;
    const tile = (lab, val, sub, c) => `<div class="card stat"><div class="lab">${lab}</div><div class="val ${c}">${val}</div><div class="sub">${sub}</div></div>`;
    $("#keyStats").innerHTML =
      tile("개미 집중 매수 종목", G.pct(P.top10.mean_exc), "이후 20일 초과수익", G.cls(P.top10.mean_exc)) +
      tile("개미 집중 매도 종목", G.pct(P.bottom10.mean_exc), "이후 20일 초과수익", G.cls(P.bottom10.mean_exc)) +
      tile("차이 (2010~)", G.pp(P.spread), "매수 − 매도", G.cls(P.spread)) +
      tile("차이 (2023~)", G.pp(rec.mean), recentSig ? "매수 − 매도" : "통계적으로 의미 없음", recentSig ? G.cls(rec.mean) : "mut");

    if (T) {
      const g = T.gauge, t20 = (g.tests || {}).kospi_20 || {};
      G.gauge($("#gauge"), g.score);
      const pos = g.score >= 50 ? `최근 3년 상위 ${Math.max(1, Math.round(100 - g.score))}%` : `최근 3년 하위 ${Math.max(1, Math.round(g.score))}%`;
      $("#gaugeRead").innerHTML = `<div style="font-size:13px;color:var(--ink-3)">시장 전체 개인 순매수</div>
        <div style="font-size:20px;font-weight:750;margin:2px 0 6px">${pos}</div>
        <div>${g.score < 20 ? "개인이 평소보다 강하게 팔고 있습니다." : g.score > 80 ? "개인이 평소보다 강하게 사고 있습니다." : "평소 수준입니다."}</div>
        <div style="margin-top:8px;font-size:12px;color:var(--ink-3)">시장 방향을 예측하지는 못합니다.</div>`;
      const h = g.history.slice(-500);
      G.lines($("#gaugeHist"), [{ name: "점수", color: G.css("--accent"), points: h.map((d) => [d[0], d[1]]) }],
        { min: 0, max: 100, fmt: (v) => Math.round(v), h: 200, xt: 5, bands: [[80, 100, "color-mix(in srgb," + G.css("--down") + " 8%, transparent)"], [0, 20, "color-mix(in srgb," + G.css("--up") + " 8%, transparent)"]] });

      const sig20 = (x) => x.signal["20"];
      const fmtInt = (v) => (T.measure && T.measure.startsWith("m_abs")) ? G.won(v) : (T.measure === "m_z60" ? G.num(v, 2) + "σ" : (T.measure === "m_streak" ? G.num(v, 0) + "일" : G.pct(v, 1)));
      $("#topBuy").innerHTML = `<thead><tr><th class="l">종목</th><th>개인 강도</th><th>5일 등락</th><th>유사 사례</th><th>20일 하락 확률</th><th>시장 대비 부진 확률</th><th>평균 초과수익</th><th>판정</th></tr></thead><tbody>` +
        T.top_buy.slice(0, 15).map((x) => {
          const s = sig20(x);
          return `<tr><td class="nm">${G.esc(x.name)}<small>${G.esc(x.market)} · ${x.code}</small></td><td>${fmtInt(x.intensity)}</td><td class="${G.cls(x.ret5)}">${G.pct(x.ret5, 1)}</td>
          <td>${G.num(s.n)}건</td><td>${G.pct(s.p_down, 0, false)}</td><td>${G.pct(s.p_under, 0, false)}</td>
          <td class="${G.cls(s.mean_exc)}">${G.pct(s.mean_exc, 1)}</td><td>${G.pill(s.verdict)}</td></tr>`;
        }).join("") + `</tbody>`;
      if (T.notable && T.notable.length) {
        $("#notable").innerHTML = `<div class="grid g3">` + T.notable.slice(0, 3).map((x) => {
          const s = sig20(x);
          return `<div class="card"><div class="note">${G.esc(x.market)} · 5일 ${G.pct(x.ret5, 1)}</div><h3 style="font-size:18px;margin:4px 0">${G.esc(x.name)} ${G.pill(s.verdict)}</h3>
          <div style="font-size:14px">20일 뒤 시장보다 부진할 확률 <b>${G.pct(s.p_under, 0, false)}</b> <span class="mut">(비슷한 종목 ${G.pct(s.p_under_ctrl, 0, false)})</span></div>
          <div class="note" style="margin-top:6px">유사 사례 ${G.num(s.n)}건</div></div>`;
        }).join("") + `</div>`;
      } else {
        $("#notable").innerHTML = `<div class="card"><b>오늘은 눈에 띄는 종목 신호가 없습니다.</b></div>`;
      }
    }
    const names = { ind: "개인", frg: "외국인", org: "기관" }, col = { ind: G.css("--ind"), frg: G.css("--frg"), org: G.css("--org") };
    $("#investors").innerHTML = ["ind", "frg", "org"].map((k) => {
      const h = X[k].horizons["20"], rp = T ? T.recent_perf[k] : null;
      return `<div class="card stat"><div class="lab" style="color:${col[k]}">${names[k]} 집중 매수 종목</div>
        <div class="val ${G.cls(h.top10.mean)}">${G.pct(h.top10.mean)}</div>
        <div class="sub">이후 20일 초과수익${G.sig(h.top10.t) ? "" : " · 의미 없음"}</div>
        ${rp ? `<div class="sub mut">최근 ${rp.days}일: ${G.pct(rp.mean_exc20)}</div>` : ""}</div>`;
    }).join("");
    $("#invLegend").innerHTML = ["ind", "frg", "org"].map((k) => `<span><i style="background:${col[k]}"></i>${names[k]}</span>`).join("");
    const yrs = Object.keys(R.investors.ind.by_year_20d);
    G.lines($("#invYears"), ["ind", "frg", "org"].map((k) => ({ name: names[k], color: col[k], points: yrs.map((y) => [y, (R.investors[k].by_year_20d[y] || {}).mean_exc ?? null]) })),
      { zero: true, fmt: (v) => G.pct(v, 1), h: 220, xt: 9, xlen: 4 });
  }
  G.rerender = render;
  render();
  G.footer();
})();
