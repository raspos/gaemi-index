(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY;
  G.nav("war");
  const st = { h: "20", yrMetric: "mean_exc", cond: "all", pair: "ind_buy_frg_sell" };
  const qMap = Object.fromEntries(((R.multiple_testing && R.multiple_testing.tests) || []).map((x) => [x.test, x.q]));
  const WAR_KEYS = ["ind_buy_frg_sell", "frg_buy_ind_sell", "ind_buy_org_sell", "org_buy_ind_sell", "ind_buy_both_sell"];
  const TODAY_PAIRS = [["ind_buy_frg_sell", "개인 매수 · 외국인 매도"], ["frg_buy_ind_sell", "외국인 매수 · 개인 매도"], ["ind_buy_org_sell", "개인 매수 · 기관 매도"]];
  const col = () => ({ ind: G.css("--ind"), frg: G.css("--frg"), org: G.css("--org") });
  const names = { ind: "개인", frg: "외국인", org: "기관" };

  function drawWar() {
    const C = col();
    const items = WAR_KEYS.map((k) => {
      const w = R.war[k], s = w[st.h] || {};
      const c = w.buyer === "개인" ? C.ind : w.buyer === "외국인" ? C.frg : C.org;
      return { k, w, s, label: w.label.replace(" vs ", "\nvs ").split(" vs ")[0], fullLabel: w.label, value: s.mean_exc, lo: s.ci && s.ci[0], hi: s.ci && s.ci[1], color: c,
               tip: `${w.label} (${st.h}일)<br>평균 초과수익 ${G.pct(s.mean_exc)} (t=${s.t})<br>매수 측 승률 ${G.pct(s.buyer_win_rate, 1, false)}` };
    });
    G.bars($("#warChart"), items.map((x, i) => ({
      label: ["개매·외도", "외매·개도", "개매·기도", "기매·개도", "개매·쌍매도"][i],
      value: x.value, lo: x.lo, hi: x.hi, color: x.color, tip: x.tip,
    })), { h: 260 });
    $("#warTbl").innerHTML = `<thead><tr><th class="l">대결 구도</th><th>매수 측</th><th>평균 초과수익</th><th>중앙값</th><th>매수 측 승률</th><th>하락 확률</th><th>t</th><th>q</th><th>표본</th></tr></thead><tbody>` +
      items.map(({ k, w, s }) => {
        const qv = qMap[`war.${k}.h${st.h}`];
        return `<tr><td class="l" style="white-space:normal"><b>${G.esc(w.label)}</b></td><td>${G.esc(w.buyer)}</td>
          <td class="${G.sig(s.t) ? G.cls(s.mean_exc) : "mut"}">${G.pct(s.mean_exc)}</td>
          <td class="${G.cls(s.median_exc)}">${G.pct(s.median_exc)}</td>
          <td>${G.pct(s.buyer_win_rate, 1, false)}</td>
          <td>${G.pct(s.p_down, 1, false)}</td>
          <td>${s.t ?? "–"}</td><td>${qv ?? "–"}</td><td>${G.num(s.n)}건</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function drawYear() {
    const C = col(), yrs = Object.keys(R.investors.ind.by_year_20d);
    $("#yrLegend").innerHTML = ["ind", "frg", "org"].map((k) => `<span><i style="background:${C[k]}"></i>${names[k]}</span>`).join("");
    const isWin = st.yrMetric === "win_rate";
    G.lines($("#yrLines"), ["ind", "frg", "org"].map((k) => ({
      name: names[k], color: C[k],
      points: yrs.map((y) => [y, (R.investors[k].by_year_20d[y] || {})[st.yrMetric] ?? null]),
    })), { zero: !isWin, min: isWin ? 0.35 : undefined, max: isWin ? 0.65 : undefined, fmt: (v) => G.pct(v, 1, !isWin), h: 240, xt: 9, xlen: 4 });
  }

  function drawCond() {
    let rows = (R.conditions && R.conditions.cells) || [];
    if (st.cond === "sig") rows = rows.filter((c) => (c.ind_top10_q != null && c.ind_top10_q < 0.05) || (c.ind_minus_frg_q != null && c.ind_minus_frg_q < 0.05));
    if (!rows.length) {
      $("#condTbl").innerHTML = `<tbody><tr><td class="l mut" style="padding:14px">BH-FDR 보정 후 유의한 조건이 없습니다.</td></tr></tbody>`;
      return;
    }
    $("#condTbl").innerHTML = `<thead><tr><th class="l">기간</th><th class="l">국면</th><th class="l">시장</th><th class="l">규모</th><th>개인 상위10%</th><th>q</th><th>외국인 상위10%</th><th>개인−외국인</th><th>차이 q</th><th>표본</th></tr></thead><tbody>` +
      rows.map((c) => {
        const ind = c.ind_top10 || {}, d = c.ind_minus_frg || {};
        return `<tr><td class="l">${G.esc(c.period)}</td><td class="l">${G.esc(c.regime)}</td><td class="l">${G.esc(c.market)}</td><td class="l">${G.esc(c.size)}</td>
          <td class="${G.sig(ind.t) ? G.cls(ind.mean_exc) : "mut"}">${G.pct(ind.mean_exc)} <span class="mut">(t=${ind.t ?? "–"})</span></td>
          <td>${c.ind_top10_q ?? "–"}</td>
          <td class="${G.cls(c.frg_top10_mean_exc)}">${G.pct(c.frg_top10_mean_exc)}</td>
          <td class="${G.sig(d.t) ? G.cls(d.spread) : "mut"}">${G.pp(d.spread)} <span class="mut">(t=${d.t ?? "–"})</span></td>
          <td>${c.ind_minus_frg_q ?? "–"}</td><td>${G.num(ind.n)}</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function drawTodayWar() {
    if (!T || !T.war) {
      $("#todayWarLead").textContent = "오늘 수급 데이터를 불러오지 못했습니다.";
      $("#todayWarTbl").innerHTML = "";
      return;
    }
    $("#todayWarLead").textContent = `${T.as_of} 장 마감 기준 당일 순매수 강도 순위가 엇갈린 상위 종목과 과거 유사 사례 성적.`;
    const rows = T.war[st.pair] || [];
    if (!rows.length) {
      $("#todayWarTbl").innerHTML = `<tbody><tr><td class="l mut" style="padding:14px">해당 조건의 종목이 없습니다.</td></tr></tbody>`;
      return;
    }
    $("#todayWarTbl").innerHTML = `<thead><tr><th class="l">종목</th><th>개인 1일</th><th>외국인 1일</th><th>기관 1일</th><th>5일 등락</th><th>20일 부진확률</th><th>평균 초과수익</th><th>판정</th></tr></thead><tbody>` +
      rows.map((x) => {
        const s = (x.signal && x.signal["20"]) || {};
        return `<tr><td class="nm">${G.esc(x.name)}<small>${G.esc(x.market)} · ${x.code}</small></td>
          <td class="${G.cls(x.ind1)}">${G.pct(x.ind1, 1)}</td><td class="${G.cls(x.frg1)}">${G.pct(x.frg1, 1)}</td><td class="${G.cls(x.org1)}">${G.pct(x.org1, 1)}</td>
          <td class="${G.cls(x.ret5)}">${G.pct(x.ret5, 1)}</td>
          <td>${G.pct(s.p_under, 0, false)} <span class="mut">(비교 ${G.pct(s.p_under_ctrl, 0, false)})</span></td>
          <td class="${G.cls(s.mean_exc)}">${G.pct(s.mean_exc, 1)}</td><td>${G.pill(s.verdict)}</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function render() {
    const C = col(), X = R.extra.by_investor;
    $("#warSub").textContent = `분석 ${R.sample.start} ~ ${R.sample.end_signal} · 종목-일 ${G.num(R.sample.eligible_stock_days)}건 · 세 주체 순매수 합이 약 0이라 외국인·기관 결과는 개인의 거울상에 가깝다.`;
    $("#warDef").textContent = (R.war && R.war.definition) || "";
    G.seg($("#warH"), [["5", "5거래일"], ["20", "20거래일"], ["60", "60거래일"]], st.h, (v) => { st.h = v; drawWar(); });
    drawWar();

    $("#invBuyLegend").innerHTML = ["ind", "frg", "org"].map((k) => `<span><i style="background:${C[k]}"></i>${names[k]} 집중 매수 (상위 10%)</span>`).join("");
    G.groupBars($("#invBuyChart"), ["1", "5", "10", "20", "60"].map((h) => ({
      label: h + "일",
      values: ["ind", "frg", "org"].map((k) => {
        const t10 = X[k].horizons[h].top10;
        return { name: names[k], value: t10.mean, lo: t10.ci && t10.ci[0], hi: t10.ci && t10.ci[1], t: t10.t, color: C[k] };
      }),
    })), { h: 250 });

    $("#invCmpTbl").innerHTML = `<thead><tr><th class="l">투자 주체 (20거래일)</th><th>상위 10% (집중 매수)</th><th>하위 10% (집중 매도)</th><th>매수 효과 (회전율 맞춤)</th><th>매도 효과 (회전율 맞춤)</th><th>상위 − 하위 차이</th></tr></thead><tbody>` +
      ["ind", "frg", "org"].map((k) => {
        const h20 = X[k].horizons["20"], tm = h20.turnover_matched || {};
        const fmtCell = (o) => !o ? "–" : `<span class="${G.sig(o.t) ? G.cls(o.mean) : "mut"}">${G.pct(o.mean)}</span> <span class="mut">(t=${o.t})</span>`;
        return `<tr><td class="l"><b style="color:${C[k]}">${names[k]}</b></td><td>${fmtCell(h20.top10)}</td><td>${fmtCell(h20.bottom10)}</td>
          <td>${fmtCell(tm.buy_effect)}</td><td>${fmtCell(tm.sell_effect)}</td><td>${fmtCell(h20.spread)}</td></tr>`;
      }).join("") + `</tbody>`;

    G.seg($("#yrMetric"), [["mean_exc", "평균 초과수익"], ["win_rate", "승률"]], st.yrMetric, (v) => { st.yrMetric = v; drawYear(); });
    drawYear();

    G.seg($("#condFilter"), [["all", "전체 36개 조건"], ["sig", "보정 유의 조건 (q<0.05)"]], st.cond, (v) => { st.cond = v; drawCond(); });
    drawCond();

    G.seg($("#todayWarPair"), TODAY_PAIRS, st.pair, (v) => { st.pair = v; drawTodayWar(); });
    drawTodayWar();
  }
  G.rerender = render;
  render();
  G.footer();
})();
