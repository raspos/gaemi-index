(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY;
  G.nav("method");

  function render() {
    $("#mSub").textContent = `분석 구간 ${R.sample.start} ~ ${R.sample.end_signal} · 하루 평균 적격 ${G.num(R.sample.eligible_per_day_median)}종목 · 종목-일 ${G.num(R.sample.eligible_stock_days)}건.`;
    $("#univNote").textContent = "유니버스: 코스피·코스닥 일반 보통주(스팩·리츠·외국기업·우선주 제외). 적격 조건: 신호일 종가 1,000원 이상, 최근 20거래일 평균 거래대금 1억원 이상, 상장 60거래일 경과, 신호일과 다음 거래일 모두 거래 존재.";

    const P = R.primary;
    const rows = [
      ["기본 (t+1 종가 진입 · 시장·시총 대비 초과수익)", P.spread, P.t],
      ["기본 (원수익률 상위 10% − 하위 10%)", P.next_day_close_entry_raw_spread && P.next_day_close_entry_raw_spread.spread, P.next_day_close_entry_raw_spread && P.next_day_close_entry_raw_spread.t],
      ["진입 시점 민감도 (t일 당일 종가 진입 · 실제 불가, 원수익률)", P.same_day_close_entry_raw_spread && P.same_day_close_entry_raw_spread.spread, P.same_day_close_entry_raw_spread && P.same_day_close_entry_raw_spread.t],
      ["상장폐지 최악 가정 (정리매매 미거래 비자발적 폐지 −100%, 전체)", P.delisting_worst_case_raw_spread && P.delisting_worst_case_raw_spread.spread, P.delisting_worst_case_raw_spread && P.delisting_worst_case_raw_spread.t],
      ["상장폐지 최악 가정 (2023년 이후)", P.delisting_worst_case_raw_spread_since_2023 && P.delisting_worst_case_raw_spread_since_2023.spread, P.delisting_worst_case_raw_spread_since_2023 && P.delisting_worst_case_raw_spread_since_2023.t],
    ];
    $("#sensTbl").innerHTML = `<thead><tr><th class="l">민감도 비교 (20거래일 상위 10% − 하위 10%)</th><th>차이</th><th>t</th></tr></thead><tbody>` +
      rows.map((r) => `<tr><td class="l" style="white-space:normal">${G.esc(r[0])}</td><td class="${G.cls(r[1])}">${r[1] == null ? "–" : G.pp(r[1])}</td><td>${r[2] ?? "–"}</td></tr>`).join("") + `</tbody>`;
    $("#costNote").textContent = P.cost_note || "";

    const M = R.model || {}, h20 = (M.horizons && M.horizons["20"] && M.horizons["20"].under) || {};
    const mLab = (R.measures && R.measures[M.selected_measure]) ? R.measures[M.selected_measure].label : M.selected_measure;
    const mg = (M.market_gauge && M.market_gauge.tests) || {};
    $("#modelSpec").innerHTML = `<ul style="margin:0;padding-left:18px;color:var(--ink-2);line-height:1.7">
      <li><b>강건성 및 다중검정:</b> 시차 20·40·60 Newey–West 표준오차, 20일 비중복 표본 20개, 월평균 군집 검정을 함께 점검했고, 탐색적 검정 <b>${G.num((R.multiple_testing && R.multiple_testing.n_tests) || 0)}건</b>에 Benjamini–Hochberg FDR 5%를 적용했습니다.</li>
      <li><b>회전율 통제:</b> 개인 순매수가 0에 가까운 중간 분위의 회전율이 다르므로, 20일 회전율(<code>logturn20</code> = 20일 평균 거래대금÷시가총액)을 Fama–MacBeth 회귀에 포함하고 회전율 5분위 안에서 매수·매도 효과를 따로 분해했습니다.</li>
      <li><b>종목 신호 모형:</b> ${G.esc(M.cells || "540칸")}과 ${G.esc(M.control_cells || "54칸")}를 비교하며, 2018년 이후 사례만 조회표에 사용해 최근 시장 변화를 반영합니다. 선택된 강도 산식은 <b>${G.esc(M.selected_measure || "–")}</b> (${G.esc(mLab || "")})입니다(${G.esc(M.selection_rule || "")}).</li>
      <li><b>모형 판정 규칙:</b> 2018년 이후 사례 300건 미만이면 ‘판단 유보’, 수급 포함 모형의 표본 외 Brier 개선율(${h20.skill_vs_ctrl_pct ?? "–"}%, t=${h20.daily_improvement_t ?? "–"})이 0 이하이거나 540칸 BH-FDR q ≥ 0.05면 ‘신호 없음’, q &lt; 0.05면 ‘하락 위험’ 또는 ‘상대 우위’로 분류합니다.</li>
      <li><b>시장 전체 게이지 한계:</b> 시장 전체 개인 5일 순매수 강도의 직전 3년 백분위는 2013년 이후 코스피·코스닥 방향 예측력(20일 기울기 t: 코스피 ${(mg.kospi_20 || {}).t ?? "–"}, 코스닥 ${(mg.kosdaq_20 || {}).t ?? "–"})이 확인되지 않았습니다.</li>
    </ul>`;
  }
  G.rerender = render;
  render();
  G.footer();
})();
