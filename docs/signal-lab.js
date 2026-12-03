(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, X = R.extra.by_investor;
  G.nav("lab");
  const names = { ind: "개인", frg: "외국인", org: "기관" };
  const col = () => ({ ind: G.css("--ind"), frg: G.css("--frg"), org: G.css("--org") });
  const st = { period: "all", regime: "all", market: "all", h: "20", metric: "mean_exc" };
  const METRIC = { mean_exc: ["시장·규모 대비 초과수익(평균)", G.pct], p_exc_neg: ["시장 대비 부진 확률", (v, d) => G.pct(v, d, false)], p_down: ["하락 확률", (v, d) => G.pct(v, d, false)], mean_raw: ["수익률(평균)", G.pct] };

  function decChart() {
    const key = `${st.period}|${st.regime}|${st.market}`, decs = R.lab[key][st.h], [lab, fmt] = METRIC[st.metric];
    const isP = st.metric.startsWith("p_");
    const items = decs.map((d, i) => ({
      label: i === 0 ? "1 (매도)" : i === 9 ? "10 (매수)" : String(i + 1), value: d[st.metric],
      lo: st.metric === "mean_exc" && d.ci ? d.ci[0] : null, hi: st.metric === "mean_exc" && d.ci ? d.ci[1] : null,
      color: i >= 8 ? G.css("--ind") : i <= 1 ? G.css("--ink-3") : "color-mix(in srgb," + G.css("--ink-3") + " 45%, transparent)",
      tip: `${i + 1}분위 · ${lab} ${fmt(d[st.metric], 2)} · 표본 ${G.num(d.n)}건`,
    }));
    const base = isP ? 0.5 : 0;
    const vals = items.map((d) => d.value).filter((v) => v != null);
    G.bars($("#decChart"), items, { h: 280, base, fmt: (v, d) => fmt(v, d), min: isP ? Math.min(...vals) - 0.01 : undefined, max: isP ? Math.max(...vals) + 0.01 : undefined });
    const top = decs[9], bot = decs[0];
    $("#decNote").innerHTML = `${lab}: 개미 집중 매수(10분위) <b>${fmt(top[st.metric], 2)}</b> vs 집중 매도(1분위) <b>${fmt(bot[st.metric], 2)}</b> · 보유 ${st.h}거래일 · 10분위 표본 ${G.num(top.n)}건. 막대 위 선은 95% 신뢰구간(날짜 간 자기상관 보정).`;
  }

  function render() {
    const P = R.primary, ind20 = X.ind.horizons["20"], C = col();
    $("#labSub").textContent = `${R.sample.start} ~ ${R.sample.end_signal} · 하루 평균 ${G.num(R.sample.eligible_per_day_median)}개 종목 · 종목-일 ${G.num(R.sample.eligible_stock_days)}건 · 상장폐지 종목 포함`;
    G.seg($("#cPeriod"), [["all", "전체"], ["p2010s", "2010~19"], ["covid", "동학개미"], ["p2022", "2022~"]], st.period, (v) => { st.period = v; decChart(); });
    G.seg($("#cRegime"), [["all", "전체"], ["up", "상승장"], ["down", "하락장"]], st.regime, (v) => { st.regime = v; decChart(); });
    G.seg($("#cMarket"), [["all", "전체"], ["kospi", "코스피"], ["kosdaq", "코스닥"]], st.market, (v) => { st.market = v; decChart(); });
    G.seg($("#cH"), [["5", "5일"], ["20", "20일"], ["60", "60일"]], st.h, (v) => { st.h = v; decChart(); });
    G.seg($("#cMetric"), [["mean_exc", "초과수익"], ["p_exc_neg", "부진 확률"], ["p_down", "하락 확률"], ["mean_raw", "수익률"]], st.metric, (v) => { st.metric = v; decChart(); });
    decChart();

    // 매수·매도 효과
    const tm = ind20.turnover_matched;
    const tile = (lab, o, sub) => `<div class="card stat"><div class="lab">${lab}</div><div class="val ${G.sig(o.t) ? G.cls(o.mean) : "mut"}">${G.pct(o.mean)}</div><div class="sub">${sub} · t=${o.t}</div></div>`;
    $("#buySell").innerHTML = tile("개미 집중 매수 종목", ind20.top10, "20거래일, 시장·규모 대비") + tile("개미 집중 매도 종목", ind20.bottom10, "20거래일, 시장·규모 대비") +
      tile("산 쪽 효과 (회전율 맞춤)", tm.buy_effect, "상위 10% − 중간 분위") + tile("판 쪽 효과 (회전율 맞춤)", tm.sell_effect, "중간 분위 − 하위 10%");
    const ch = P.decile_characteristics || {};
    $("#turnNote").innerHTML = `개인 순매수가 0에 가까운 중간 분위는 회전율(거래대금÷시가총액)이 다른 분위와 달라, 그대로 비교하면 회전율 효과가 섞입니다. ` +
      (ch.logturn20 ? `분위별 평균 로그 회전율: ${ch.logturn20.map((v) => v.toFixed(2)).join(" / ")}. ` : "") + `그래서 회전율 5분위 안에서 상위·중간·하위를 따로 잡아 평균했습니다.`;

    // 보유 기간
    const HS = ["1", "5", "10", "20", "60"];
    $("#hLegend").innerHTML = ["ind", "frg", "org"].map((k) => `<span><i style="background:${C[k]}"></i>${names[k]}</span>`).join("");
    G.groupBars($("#hChart"), HS.map((h) => ({ label: h + "일", values: ["ind", "frg", "org"].map((k) => { const s = X[k].horizons[h].spread; return { name: names[k], value: s.mean, lo: s.ci && s.ci[0], hi: s.ci && s.ci[1], t: s.t, color: C[k] }; }) })), { h: 260 });
    const inc = R.extra.increments;
    $("#incTbl").innerHTML = `<thead><tr><th class="l">하루 평균 더해진 차이</th><th>1일째</th><th>2~5일</th><th>6~20일</th><th>21~60일</th></tr></thead><tbody>` +
      ["ind", "frg", "org"].map((k) => `<tr><td>${names[k]}</td>${["d1", "d2_5", "d6_20", "d21_60"].map((d) => `<td class="${G.cls(inc[k].per_day[d])}">${G.pp(inc[k].per_day[d], 3)}</td>`).join("")}</tr>`).join("") + `</tbody>`;

    // FM
    const fm = R.fama_macbeth["20"].full;
    $("#fmTbl").innerHTML = `<thead><tr><th class="l">변수</th><th>계수</th><th>t</th></tr></thead><tbody>` +
      Object.values(fm).map((v) => `<tr><td>${G.esc(v.label)}</td><td class="${G.sig(v.t) ? G.cls(v.coef) : "mut"}">${G.pp(v.coef)}${G.tstar(v.t)}</td><td>${v.t}</td></tr>`).join("") + `</tbody>`;
    const ds = R.double_sort.ret20.by_quintile;
    G.bars($("#dsChart"), ds.map((q) => ({ label: ["급락", "하락", "보합", "상승", "급등"][q.quintile - 1], value: q.spread, lo: q.ci && q.ci[0], hi: q.ci && q.ci[1], color: G.css("--ind"), tip: `직전 20일 ${q.quintile}분위 · 차이 ${G.pp(q.spread)} (t=${q.t})` })), { h: 230, fmt: G.pct });

    // 규모
    $("#szLegend").innerHTML = ["ind", "frg", "org"].map((k) => `<span><i style="background:${C[k]}"></i>${names[k]}</span>`).join("") + `<span class="mut">시장 안 시가총액 5분위, 상위−하위 20거래일 초과수익 차이</span>`;
    G.groupBars($("#szChart"), [0, 1, 2, 3, 4].map((i) => ({ label: ["소형", "중소형", "중형", "중대형", "대형"][i], values: ["ind", "frg", "org"].map((k) => { const s = X[k].horizons["20"].by_size[i].spread; return { name: names[k], value: s.mean, lo: s.ci && s.ci[0], hi: s.ci && s.ci[1], t: s.t, color: C[k] }; }) })), { h: 250 });

    // 연도
    const by = P.by_year;
    G.bars($("#yrChart"), Object.entries(by).map(([y, v]) => ({ label: y.slice(2), value: v.spread, color: G.sig(v.t) ? G.css("--ind") : "color-mix(in srgb," + G.css("--ind") + " 40%, transparent)", tip: `${y}년 차이 ${G.pp(v.spread)} (t=${v.t})` })), { h: 230 });
    $("#eraTbl").innerHTML = `<thead><tr><th class="l">시대</th>${["ind", "frg", "org"].map((k) => `<th>${names[k]}</th>`).join("")}</tr></thead><tbody>` +
      Object.keys(ind20.eras).map((e) => `<tr><td class="l">${G.esc(ind20.eras[e].label)}</td>${["ind", "frg", "org"].map((k) => { const s = X[k].horizons["20"].eras[e].spread; return `<td class="${G.sig(s.t) ? G.cls(s.mean) : "mut"}">${G.pp(s.mean)}<br><span class="mut">t=${s.t}</span></td>`; }).join("")}</tr>`).join("") + `</tbody>`;

    // 국면
    const rg = R.regime;
    $("#regLead").textContent = rg.definition + ".";
    $("#regLegend").innerHTML = `<span><i style="background:${G.css("--down")}"></i>하락장</span><span><i style="background:${G.css("--up")}"></i>상승장</span><span class="mut">개인 상위−하위 초과수익 차이</span>`;
    G.groupBars($("#regChart"), ["5", "20", "60"].map((h) => ({ label: h + "거래일", values: [["down", "하락장", G.css("--down")], ["up", "상승장", G.css("--up")]].map(([k, l, c]) => ({ name: l, value: rg[k][h].spread, lo: rg[k][h].ci && rg[k][h].ci[0], hi: rg[k][h].ci && rg[k][h].ci[1], t: rg[k][h].t, color: c })) })), { h: 230 });

    // 강건성
    const rb = ind20.robustness;
    const rows = [
      ["Newey–West 시차 20 (기본)", rb.nw_lag20.mean, rb.nw_lag20.t],
      ["Newey–West 시차 40", rb.nw_lag40.mean, rb.nw_lag40.t],
      ["Newey–West 시차 60", rb.nw_lag60.mean, rb.nw_lag60.t],
      [`겹치지 않는 20일 간격 표본 (20개, 각 ${rb.nonoverlap_20d.n_per_sample}개월분)`, null, `중앙값 ${rb.nonoverlap_20d.t_median} · 최소 ${rb.nonoverlap_20d.t_min}`],
      ["월평균 스프레드", rb.monthly_mean_nw1.mean, rb.monthly_mean_nw1.t],
      ["신호 당일 종가 진입(실제 불가, 비교용)", P.same_day_close_entry_raw_spread.spread, P.same_day_close_entry_raw_spread.t],
    ];
    if (P.delisting_worst_case_raw_spread) rows.push(["상장폐지 최악 가정(정리매매 가격 없으면 −100%)", P.delisting_worst_case_raw_spread.spread, P.delisting_worst_case_raw_spread.t]);
    $("#robTbl").innerHTML = `<thead><tr><th class="l">점검</th><th>차이</th><th>t</th></tr></thead><tbody>` + rows.map((r) => `<tr><td class="l" style="white-space:normal">${r[0]}</td><td>${r[1] == null ? "–" : G.pp(r[1])}</td><td>${r[2]}</td></tr>`).join("") + `</tbody>`;
    const oo = ind20.oos;
    $("#oosTbl").innerHTML = `<thead><tr><th class="l">구간</th><th>차이</th><th>t</th></tr></thead><tbody>` +
      [["발견 구간 2010~2017", oo.discovery_2010_2017], ["검증 구간 2018~", oo.holdout_2018_], ["최근 2023~", oo.recent_2023_]].map(([l, o]) => `<tr><td class="l">${l}</td><td class="${G.sig(o.t) ? G.cls(o.mean) : "mut"}">${G.pp(o.mean)}</td><td>${o.t}</td></tr>`).join("") + `</tbody>`;
    G.lines($("#rollChart"), [{ name: "3년 롤링 차이", color: G.css("--ind"), points: oo.rolling_3y.map((r) => [r.window, r.mean]) }], { zero: true, fmt: (v) => G.pct(v, 1), h: 170, xt: 5, xlen: 9 });
    const wf = R.model.horizons;
    $("#wfTbl").innerHTML = `<thead><tr><th class="l">예측 대상</th><th>보유</th><th>기저율 Brier</th><th>수급 없는 비교 모형</th><th>수급 포함 모형</th><th>개선율</th><th>개선 연도</th></tr></thead><tbody>` +
      ["5", "20", "60"].flatMap((h) => [["down", "하락 여부"], ["under", "시장 대비 부진 여부"]].map(([k, l]) => { const w = wf[h][k]; return `<tr><td class="l">${l}</td><td>${h}일</td><td>${w.brier_base}</td><td>${w.brier_ctrl}</td><td>${w.brier_full}</td><td>${w.skill_vs_ctrl_pct}% (t=${w.daily_improvement_t})</td><td>${w.years_positive}/${w.years_total}</td></tr>`; })).join("") + `</tbody>`;
    $("#wfNote").innerHTML = `Brier 점수는 확률 예측의 오차(낮을수록 좋음). 신호일마다 그날까지 결과가 확정된 과거 사례만으로 확률을 정했습니다(${wf["20"].under.eval_start} 이후 ${G.num(wf["20"].under.eval_obs)}건). 선택된 강도 산식: ${G.esc(R.model.selected_measure)}. 개선율이 꾸준히 양수이지만 크기는 작아, 개별 종목의 방향을 맞히는 도구로 쓰기엔 정보가 제한적입니다.`;

    // 산식
    const q = Object.fromEntries(R.multiple_testing.tests.map((t) => [t.test, t.q]));
    const HS2 = ["1", "5", "20", "60"];
    $("#msTbl").innerHTML = `<thead><tr><th class="l">강도 산식</th>${HS2.map((h) => `<th>${h}일</th>`).join("")}<th>20일 q</th></tr></thead><tbody>` +
      Object.entries(R.measures).map(([k, v]) => `<tr><td class="l" style="white-space:normal">${G.esc(v.label)}</td>${HS2.map((h) => { const s = v.horizons[h].spread; return `<td class="${G.sig(s.t) ? G.cls(s.spread) : "mut"}">${G.pp(s.spread)}<br><span class="mut">t=${s.t}</span></td>`; }).join("")}<td>${k === "m_amt5" ? "1차" : q[`measures.${k}.h20`] ?? "–"}</td></tr>`).join("") + `</tbody>`;

    // 업종
    const ind = R.industries.filter((x) => x.mean_exc != null);
    const pick = ind.slice(0, 8).concat(ind.slice(-8));
    G.bars($("#indChart"), pick.map((x) => ({ label: x.industry.length > 9 ? x.industry.slice(0, 9) + "…" : x.industry, value: x.mean_exc, color: G.sig(x.t) ? (x.mean_exc > 0 ? G.css("--up") : G.css("--down")) : "color-mix(in srgb," + G.css("--ink-3") + " 45%, transparent)", tip: `${x.industry} · ${G.pct(x.mean_exc)} (t=${x.t}, q=${x.q}) · ${G.num(x.n)}건` })), { h: 300, rot: true });
  }
  G.rerender = render;
  render();
  G.footer();
})();
