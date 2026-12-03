(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY, S = window.SIGNAL_STORIES;
  G.nav("home");
  function render() {
    const P = R.primary, X = R.extra.by_investor, ind20 = X.ind.horizons["20"];
    const rec = ind20.oos.recent_2023_, pre = ind20.eras.pre.spread;
    $("#asof").textContent = `분석 ${R.sample.start} ~ ${R.sample.end_signal} · 오늘 신호 ${T ? T.as_of : "–"} 장 마감 기준`;
    const recentSig = G.sig(rec.t);
    const primSig = G.sig(P.t);
    const vrd = (S && S.verdict) || (primSig ? (P.spread > 0 ? "순지표" : "역지표") : "구분 없음");
    const ansHtml = vrd === "순지표"
      ? `아니다. 오히려 <em>개미가 몰린 종목이 이후 더 올랐다.</em>`
      : vrd === "역지표"
        ? `그렇다. <em>개미가 몰린 종목은 이후 더 부진했다.</em>`
        : `통계적으로 <em>뚜렷한 방향 차이가 구분되지 않았다.</em>`;
    const M = R.measures || {};
    const mAmt5 = M.m_amt5 && M.m_amt5.horizons["20"].spread.spread;
    const mMcap5 = M.m_mcap5 && M.m_mcap5.horizons["20"].spread.spread;
    const mZ60 = M.m_z60 && M.m_z60.horizons["20"].spread.spread;
    const measureDetail = (mAmt5 != null && mMcap5 != null && mZ60 != null)
      ? `산식별: 거래대금 대비 ${G.pp(mAmt5)} · 시총 대비 ${G.pp(mMcap5)} · 60일 표준화 ${G.pp(mZ60)}. `
      : "";
    const subAns = vrd === "순지표"
      ? `다만 산식에 따라 크기가 다르고, ${recentSig ? "2023년 이후에는 우위가 크게 줄었다" : "2023년 이후에는 통계적으로 구분되지 않을 만큼 줄었다"}.`
      : vrd === "역지표"
        ? `다만 산식에 따라 크기가 다르고, ${recentSig ? "2023년 이후에는 폭이 달라졌다" : "2023년 이후에는 통계적으로 구분되지 않을 만큼 줄었다"}.`
        : "2010년 이후 전체 표본에서도 통계적으로 구분되는 우위가 확인되지 않았다.";
    $("#answer").innerHTML = `<div class="q">2010년 이후 코스피·코스닥 종목-일 ${G.num(R.sample.eligible_stock_days)}건으로 검증한 답</div>
      <div class="a">${ansHtml}<br>${subAns}</div>
      <div class="foot">상위 10% − 하위 10% 20거래일 초과수익 차이: 2010년대 ${G.pp(pre.mean)} → 2023년 이후 ${G.pp(rec.mean)} (t=${rec.t}). ${measureDetail}다음 날 종가 매수, 같은 시장·시총 대비. <a href="lab.html">근거 보기</a></div>`;
    const tile = (lab, val, sub, c) => `<div class="card stat"><div class="lab">${lab}</div><div class="val ${c}">${val}</div><div class="sub">${sub}</div></div>`;
    $("#keyStats").innerHTML =
      tile("개미 집중 매수 종목", G.pct(P.top10.mean_exc), `이후 20거래일 초과수익 · t=${P.top10.t}`, G.cls(P.top10.mean_exc)) +
      tile("개미 집중 매도 종목", G.pct(P.bottom10.mean_exc), `이후 20거래일 초과수익 · t=${P.bottom10.t}`, G.cls(P.bottom10.mean_exc)) +
      tile("차이 (2010~)", G.pp(P.spread), `95% 구간 ${G.pp(P.ci[0])} ~ ${G.pp(P.ci[1])}`, G.cls(P.spread)) +
      tile("최근 차이 (2023~)", G.pp(rec.mean), recentSig ? `t=${rec.t}, 유의` : `t=${rec.t}, 통계적으로 구분 안 됨`, recentSig ? G.cls(rec.mean) : "mut");

    if (T) {
      const g = T.gauge, t20 = (g.tests || {}).kospi_20 || {};
      G.gauge($("#gauge"), g.score);
      const pos = g.score >= 50 ? `최근 3년 중 상위 ${Math.max(1, Math.round(100 - g.score))}%` : `최근 3년 중 하위 ${Math.max(1, Math.round(g.score))}%`;
      $("#gaugeLead").textContent = `시장 전체 개인 순매수 강도(적격 ${G.num(T.eligible)}종목, 5일)를 최근 3년 분포 안의 위치(0~100)로 나타냈습니다.`;
      $("#gaugeRead").innerHTML = `<div style="font-size:13px;color:var(--ink-3)">${G.esc(g.date)} 기준</div>
        <div style="font-size:20px;font-weight:750;margin:2px 0 6px">${pos}</div>
        <div>개인 5일 순매수 ÷ 거래대금 <b>${G.pct(g.intensity5)}</b>. ${g.score < 20 ? "개인이 평소보다 강하게 팔고 있습니다." : g.score > 80 ? "개인이 평소보다 강하게 사고 있습니다." : "평소 범위입니다."}</div>
        <div style="margin-top:8px;font-size:12px;color:var(--ink-3)">이 점수로 이후 20거래일 코스피 방향을 맞힌 근거는 없었습니다(2013년 이후, 기울기 t=${t20.t ?? "–"}). 시장 예측 지표가 아닌 수급 온도계로만 보세요.</div>`;
      const h = g.history.slice(-500);
      G.lines($("#gaugeHist"), [{ name: "점수", color: G.css("--accent"), points: h.map((d) => [d[0], d[1]]) }],
        { min: 0, max: 100, fmt: (v) => Math.round(v), h: 200, xt: 5, bands: [[80, 100, "color-mix(in srgb," + G.css("--down") + " 8%, transparent)"], [0, 20, "color-mix(in srgb," + G.css("--up") + " 8%, transparent)"]] });

      const sig20 = (x) => x.signal["20"];
      const mLabel = (T.measure && R.measures && R.measures[T.measure]) ? R.measures[T.measure].label : "개인 순매수 강도";
      const topLead = $("#topBuy").closest("section") && $("#topBuy").closest("section").querySelector("p.lead");
      if (topLead) topLead.textContent = `${mLabel} 상위 종목과, 과거에 비슷한 수급·주가·회전율·규모였던 사례들의 이후 성적입니다.`;
      const fmtInt = (v) => (T.measure && T.measure.startsWith("m_abs")) ? G.won(v) : (T.measure === "m_z60" ? G.num(v, 2) + "σ" : (T.measure === "m_streak" ? G.num(v, 0) + "일" : G.pct(v, 1)));
      $("#topBuy").innerHTML = `<thead><tr><th class="l">종목</th><th>개인 강도</th><th>5일 등락</th><th>유사 사례</th><th>20일 하락 확률</th><th>시장 대비 부진 확률</th><th>평균 초과수익 (95%)</th><th>판정</th></tr></thead><tbody>` +
        T.top_buy.slice(0, 15).map((x) => {
          const s = sig20(x);
          return `<tr><td class="nm">${G.esc(x.name)}<small>${G.esc(x.market)} · ${x.code}</small></td><td>${fmtInt(x.intensity)}</td><td class="${G.cls(x.ret5)}">${G.pct(x.ret5, 1)}</td>
          <td>${G.num(s.n)}건</td><td>${G.pct(s.p_down, 0, false)}</td><td>${G.pct(s.p_under, 0, false)} <span class="mut">(비교 ${G.pct(s.p_under_ctrl, 0, false)})</span></td>
          <td class="${G.cls(s.mean_exc)}">${G.pct(s.mean_exc, 1)} <span class="mut">[${s.mean_exc_ci ? G.pct(s.mean_exc_ci[0], 1) + ", " + G.pct(s.mean_exc_ci[1], 1) : "–"}]</span></td><td>${G.pill(s.verdict)}</td></tr>`;
        }).join("") + `</tbody>`;
      const vc = T.verdict_counts || {};
      if (T.notable && T.notable.length) {
        $("#notable").innerHTML = `<div class="grid g3">` + T.notable.slice(0, 3).map((x) => {
          const s = sig20(x);
          return `<div class="card"><div class="note">${G.esc(x.market)} · 개인 강도 ${x.decile}분위 · 5일 ${G.pct(x.ret5, 1)}</div><h3 style="font-size:18px;margin:4px 0">${G.esc(x.name)} ${G.pill(s.verdict)}</h3>
          <div style="font-size:14px">20거래일 시장 대비 부진 확률 <b>${G.pct(s.p_under, 0, false)}</b> (수급 정보 없는 비교 집단 ${G.pct(s.p_under_ctrl, 0, false)})</div>
          <div class="note" style="margin-top:6px">2018년 이후 유사 사례 ${G.num(s.n)}건 · 평균 초과수익 ${G.pct(s.mean_exc, 1)} · 보정 q=${s.q}</div></div>`;
        }).join("") + `</div>`;
      } else {
        $("#notable").innerHTML = `<div class="card"><b>오늘은 통계적으로 구분되는 종목 신호가 없습니다.</b><div class="note" style="margin-top:4px">적격 ${G.num(T.eligible)}종목 판정: ` +
          Object.entries(vc).map(([k, v]) => `${k} ${G.num(v)}`).join(" · ") + `. 수급 정보를 더해도 비슷한 종목들과 구분되는 차이가 없다는 뜻입니다.</div></div>`;
      }
    }
    const names = { ind: "개인", frg: "외국인", org: "기관" }, col = { ind: G.css("--ind"), frg: G.css("--frg"), org: G.css("--org") };
    $("#investors").innerHTML = ["ind", "frg", "org"].map((k) => {
      const h = X[k].horizons["20"], rp = T ? T.recent_perf[k] : null;
      return `<div class="card stat"><div class="lab" style="color:${col[k]}">${names[k]} 집중 매수 종목</div>
        <div class="val ${G.cls(h.top10.mean)}">${G.pct(h.top10.mean)}</div>
        <div class="sub">2010년 이후 20거래일 초과수익 · t=${h.top10.t}${G.sig(h.top10.t) ? "" : " (구분 안 됨)"}</div>
        <div class="sub">${names[k]} 집중 매도 종목: ${G.pct(h.bottom10.mean)} (t=${h.bottom10.t})</div>
        ${rp ? `<div class="sub mut">최근 ${rp.days}개 신호일: ${G.pct(rp.mean_exc20)}</div>` : ""}</div>`;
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
