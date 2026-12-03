"""
GAEMI SIGNAL — 웹 묶음 + 데이터 스토리 자동 발굴

입력: data/signal/backtest_results.json, model_eval.json, lab_grid.json, docs/data/signal_today.json
출력: docs/data/signal_research.js (window.SIGNAL_RESEARCH), docs/data/signal_stories.js (window.SIGNAL_STORIES),
      docs/data/downloads/*.csv (분석 데이터 내려받기)

스토리 문장은 수치에서 기계적으로 만든다. 유의하지 않으면 '차이가 없다'고 쓰고, 모든 스토리에 기간·표본·산식·한계를 붙인다.
"""
import os
import json
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SIG = os.path.join(BASE, "data", "signal")
DOCS = os.path.join(BASE, "docs", "data")
DL = os.path.join(DOCS, "downloads")
os.makedirs(DL, exist_ok=True)


def J(p):
    return json.load(open(p, encoding="utf-8"))


def pct(x, nd=1, sign=True):
    if x is None:
        return "–"
    s = f"{x*100:+.{nd}f}%" if sign else f"{x*100:.{nd}f}%"
    return s


def pp(x, nd=1):
    return "–" if x is None else f"{x*100:+.{nd}f}%p"


def sig(p, q=None):
    v = q if q is not None else p
    return v is not None and v < 0.05


def main():
    B = J(os.path.join(SIG, "backtest_results.json"))
    M = J(os.path.join(SIG, "model_eval.json"))
    LAB = J(os.path.join(SIG, "lab_grid.json"))
    X = J(os.path.join(SIG, "backtest_extra.json"))
    today_p = os.path.join(DOCS, "signal_today.json")
    TD = J(today_p) if os.path.exists(today_p) else None
    qmap = {t["test"]: t["q"] for t in B["multiple_testing"]["tests"]}
    start, end = B["sample"]["start"], B["sample"]["end_signal"]
    P = B["primary"]
    sp = P["spread"]
    prim_sig = sig(P["p"])
    if prim_sig and sp < 0:
        verdict = "역지표"
        headline = f"개미가 몰린 종목은 이후 20거래일 동안 개미가 판 종목보다 {pct(abs(sp),1,False)} 덜 올랐다"
    elif prim_sig and sp > 0:
        verdict = "순지표"
        headline = f"개미가 몰린 종목이 이후 20거래일 동안 개미가 판 종목보다 {pct(sp,1,False)} 더 올랐다"
    else:
        verdict = "구분 없음"
        headline = "개미가 몰린 종목과 판 종목의 이후 20거래일 성과는 통계적으로 구분되지 않았다"
    FM = B["fama_macbeth"]["20"]["full"]["m_amt5"]
    fm_sig = sig(FM["p"])

    common_lim = "개인 순매수대금은 순매수 수량×종가 추정치. 실제 매입단가·보유 기간은 알 수 없음. 공매도 제약으로 하위 종목 매도 전략은 실제 실행이 어려움. 거래비용 미차감."
    stories = []

    def add(tag, title, body, period, n, data, formula, limits, key=None):
        stories.append({"tag": tag, "title": title, "body": body, "period": period, "n": n, "data": data,
                        "formula": formula, "limits": limits, "key": key})

    # 1. 핵심 결론
    t10, b10 = P["top10"], P["bottom10"]
    add("핵심 검증", headline + ".",
        [f"매일 개인 순매수 강도(5일 순매수대금÷거래대금) 상위 10% 종목의 20거래일 초과수익 평균은 {pct(t10['mean_exc'],2)}, 하위 10%는 {pct(b10['mean_exc'],2)}였다. 차이 {pp(sp,2)} (95% 구간 {pp(P['ci'][0],2)}~{pp(P['ci'][1],2)}, t={P['t']}).",
         f"과거 수익률·시가총액·거래대금·변동성·업종과 외국인·기관 수급을 함께 통제한 회귀에서도 개인 강도 계수는 {pp(FM['coef'],2)} (t={FM['t']})로 {'유의했다' if fm_sig else '유의하지 않았다'}."],
        f"{start} ~ {end} 신호일", f"종목-일 {B['sample']['eligible_stock_days']:,}건 (상위 10% {t10['n']:,}건)",
        "네이버 증권 투자자별 매매동향(KRX·NXT), FinanceData/marcap(KRX 일별 시세·시가총액)",
        "t+1 종가 진입, 20거래일 보유, 같은 날 같은 시장·시총 5분위 평균 대비 초과수익. 날짜별 평균의 Newey–West(20) 검정. 사전 등록 1차 검정.",
        common_lim, "primary")

    # 2. 강도 산식별 일관성
    ms = B["measures"]
    rows = []
    for k, v in ms.items():
        s20 = v["horizons"]["20"]["spread_top10_bot10"]
        rows.append((k, v["label"], s20["spread"], s20["p"], qmap.get(f"measures.{k}.h20"), v["horizons"]["20"]["monotonic_spearman"]))
    neg = [x for x in rows if x[2] is not None and x[2] < 0 and (x[0] == "m_amt5" and sig(x[3]) or sig(x[3], x[4]))]
    pos = [x for x in rows if x[2] is not None and x[2] > 0 and (x[0] == "m_amt5" and sig(x[3]) or sig(x[3], x[4]))]
    add("산식 비교", f"순매수 강도를 재는 11가지 방법 중 {len(neg)}개에서 '많이 산 종목이 부진', {len(pos)}개에서 '많이 산 종목이 우위'였다.",
        [" / ".join(f"{x[1]} {pp(x[2],2)}" for x in sorted(rows, key=lambda z: z[2] or 0)[:4]) + " …",
         "절대 금액 기준은 대형주 위주로, 거래대금·시가총액 대비 기준은 중소형주 위주로 상위 종목이 뽑힌다. 결론이 산식에 따라 달라지는지 확인하기 위한 비교다."],
        f"{start} ~ {end}", "산식별 종목-일 약 670만 건", "위와 같음",
        "각 산식으로 매일 10분위 → 상위 10% − 하위 10% 20거래일 초과수익 차이. 유의성은 BH-FDR 보정 q<0.05 기준(1차 검정 제외).",
        "11개 산식은 서로 상관이 높아 독립적인 증거 11개가 아니다. " + common_lim, "measures")

    # 3. 수급 대결
    W = B["war"]
    w1, w2 = W["ind_buy_frg_sell"]["20"], W["frg_buy_ind_sell"]["20"]
    add("GAEMI WAR", f"개인이 사고 외국인이 판 종목에서 개인이 이긴 비율은 {pct(w1['buyer_win_rate'],1,False)}, 외국인이 사고 개인이 판 종목에서 외국인이 이긴 비율은 {pct(w2['buyer_win_rate'],1,False)}였다.",
        [f"‘개인 매수·외국인 매도’ 종목의 20거래일 초과수익 평균 {pct(w1['mean_exc'],2)} (t={w1['t']}), ‘외국인 매수·개인 매도’ 종목은 {pct(w2['mean_exc'],2)} (t={w2['t']}).",
         "승리 = 매수한 쪽 방향으로 이후 초과수익이 난 경우. 평균은 날짜별 평균의 시계열 평균이고, 승률은 종목-일 기준이다."],
        f"{start} ~ {end}", f"개인매수·외국인매도 {w1['n']:,}건 / 외국인매수·개인매도 {w2['n']:,}건", "위와 같음",
        "거래대금 대비 5일 순매수 순위: 매수 측 상위 20%, 매도 측 하위 20%. 20거래일 시장·시총 대비 초과수익.",
        "외국인·기관 순매수도 수량×종가 추정. 세 투자 주체의 순매수 합은 약 0이므로 외국인·기관 결과는 개인 결과의 거울상에 가까워 독립된 증거가 아니다. 중앙값 초과수익이 음수인 분포 특성상 승률은 50%보다 낮게 나오기 쉽다. " + common_lim, "war")

    # 4. 연도별 변화
    by = P["by_year"]
    yrs = [(y, v["spread"], v["t"]) for y, v in by.items() if v["spread"] is not None]
    negy = sum(1 for _, s, _ in yrs if s < 0)
    last_full = [y for y in yrs if int(y[0]) < int(end[:4])]
    ly = last_full[-1] if last_full else yrs[-1]
    add("추세", f"{len(yrs)}개 연도 중 {negy}개 연도에서 개미 집중 매수 종목이 집중 매도 종목보다 부진했다. 가장 최근 완결 연도({ly[0]})의 차이는 {pp(ly[1],2)}.",
        ["연도별: " + ", ".join(f"{y} {pp(s,1)}" for y, s, _ in yrs)],
        f"{yrs[0][0]} ~ {yrs[-1][0]}", "연도별 신호일 약 240일", "위와 같음",
        "1차 검정 스프레드(상위 10% − 하위 10%, 20거래일 초과수익)의 연도별 평균.",
        "연도별 표본은 작아 개별 연도의 부호는 우연일 수 있다. 연도 단위 비교는 탐색적 결과. " + common_lim, "years")

    # 5. 기간 비교 (동학개미)
    PR = B["periods"]
    a, b, c = PR["p2010s"]["20"], PR["covid"]["20"], PR["p2022"]["20"]
    add("동학개미 전후", f"2010년대 {pp(a['spread'],2)} → 동학개미 시기(2020.3~2021) {pp(b['spread'],2)} → 2022년 이후 {pp(c['spread'],2)}.",
        [f"세 기간 모두 같은 산식(상위 10% − 하위 10%, 20거래일 초과수익). t값 각각 {a['t']}, {b['t']}, {c['t']} (BH 보정 q: {qmap.get('periods.p2010s.h20')}, {qmap.get('periods.covid.h20')}, {qmap.get('periods.p2022.h20')})."],
        "2010~2019 / 2020.3~2021 / 2022~", f"신호일 {a['days']:,} / {b['days']:,} / {c['days']:,}일", "위와 같음",
        "기간별 1차 검정 스프레드.",
        "동학개미 시기는 약 2년으로 짧아 구간 추정치의 불확실성이 크다. " + common_lim, "periods")

    # 6. 개미가 이긴 조건
    cells = B["conditions"]["cells"]
    win = [x for x in cells if (x["ind_top10"].get("mean_exc") or 0) > 0 and sig(x["ind_top10"].get("p"), x.get("ind_top10_q"))]
    beat = [x for x in cells if (x["ind_minus_frg"].get("spread") or 0) > 0 and sig(x["ind_minus_frg"].get("p"), x.get("ind_minus_frg_q"))]
    best = max(cells, key=lambda x: x["ind_top10"].get("mean_exc") or -9)
    add("반대 사례", (f"36개 조건 중 개미 집중 매수가 다중검정 보정 뒤에도 유의하게 시장을 이긴 조건은 {len(win)}개, 외국인 집중 매수보다 유의하게 나았던 조건은 {len(beat)}개였다."),
        [f"개미 집중 매수 성과가 가장 좋았던 조건: {best['period']} · {best['regime']} · {best['market']} · {best['size']}주 — 20거래일 초과수익 {pct(best['ind_top10'].get('mean_exc'),2)} (t={best['ind_top10'].get('t')}, q={best.get('ind_top10_q')})."]
        + ([f"외국인보다 나았던 조건: " + "; ".join(f"{x['period']}·{x['regime']}·{x['market']}·{x['size']} {pp(x['ind_minus_frg']['spread'],2)}" for x in beat[:4])] if beat else []),
        f"{start} ~ {end}", "36개 칸(기간3×국면2×시장2×규모3)", "위와 같음",
        "칸마다 개인 강도 상위 10%의 20거래일 초과수익, 외국인 강도 상위 10%와의 차이. BH-FDR 보정.",
        "칸을 나눌수록 표본이 줄고 우연한 결과가 늘어난다. 보정 q값이 0.05 이상이면 '조건부 우위'로 해석하지 않는다. " + common_lim, "conditions")

    # 7. 급락 저가매수 / 급등 추격
    dc = B["dip_chase"]
    cr, su = dc["crash"], dc["surge"]
    add("GAEMI TRAP", f"5일 새 15% 넘게 급락한 종목을 개미가 집중 매수하면 20거래일 초과수익 {pct(cr['ind_buy_top10']['20'].get('mean_exc'),2)}, 급등주 추격 매수는 {pct(su['ind_buy_top10']['20'].get('mean_exc'),2)}였다.",
        [f"같은 급락 종목 전체 평균({pct(cr['all']['20'].get('mean_exc'),2)})과의 차이 {pp(cr['buy_vs_all_20']['spread'],2)} (t={cr['buy_vs_all_20']['t']}); 급등 종목 전체({pct(su['all']['20'].get('mean_exc'),2)})와의 차이 {pp(su['buy_vs_all_20']['spread'],2)} (t={su['buy_vs_all_20']['t']})."],
        f"{start} ~ {end}", f"급락+개미매수 {cr['ind_buy_top10']['20'].get('n',0):,}건 / 급등+개미매수 {su['ind_buy_top10']['20'].get('n',0):,}건", "위와 같음",
        "직전 5거래일 수익률 ≤ −15%(급락) 또는 ≥ +15%(급등) & 개인 강도 상위 10%.",
        "급락·급등 종목은 거래정지·관리종목 지정 위험이 커 실제 체결이 어려울 수 있다. " + common_lim, "dipchase")

    # 8. 오늘 데이터 기반
    if TD:
        rp = TD["recent_perf"]
        add("최근 성적", f"최근 {rp['ind']['days']}개 신호일 동안 개미 집중 매수 종목의 20거래일 성과는 적격 종목 평균 대비 {pct(rp['ind']['mean_exc20'],2)} (외국인 {pct(rp['frg']['mean_exc20'],2)}, 기관 {pct(rp['org']['mean_exc20'],2)}).",
            [f"신호일 {rp['window'][0]} ~ {rp['window'][1]}. 각 주체의 거래대금 대비 5일 순매수 상위 10% 종목 기준."],
            f"{rp['window'][0]} ~ {rp['window'][1]}", f"신호일 {rp['ind']['days']}일", "GAEMI INDEX 영속 원장(네이버 증권 투자자별 매매동향)",
            "t+1 종가 진입 20거래일 수익률 − 같은 날 적격 종목 평균(시총 구분 없음).",
            "최근 60일은 표본이 작아 장기 결과와 다를 수 있다. 외국인·기관은 KRX 기준. " + common_lim, "recent")
        g = TD["gauge"]
        if g.get("score") is not None and (g["score"] >= 90 or g["score"] <= 10):
            k20 = (M.get("market_gauge") or {}).get("tests", {}).get("kospi_20", {})
            q20 = (M.get("market_gauge") or {}).get("tests", {}).get("kosdaq_20", {})
            kt, qt = k20.get("t"), q20.get("t")
            pred_sig = (kt is not None and abs(kt) >= 1.96) or (qt is not None and abs(qt) >= 1.96)
            gauge_note = (
                f"이 점수와 이후 20거래일 시장 수익률의 기울기는 코스피 t={kt}, 코스닥 t={qt}이다."
                if pred_sig else
                f"단, 이 점수로 이후 20거래일 코스피·코스닥 방향을 맞힌 통계적 근거는 없었다(2013년 이후 기울기 코스피 t={kt}, 코스닥 t={qt}). 시장 방향 예측 지표가 아닌 수급 온도계로만 해석한다."
            )
            gauge_lim = "시장 전체 게이지는 이후 코스피·코스닥 수익률에 대한 예측력이 확인되지 않았다(t≈0). 방향 예측 신호가 아닌 수급 위치 참고용."
            add("이례적 수급", f"시장 전체 개인 순매수 강도가 최근 3년 중 상위 {100-g['score']:.0f}% 수준" if g["score"] >= 90 else f"시장 전체 개인 순매수 강도가 최근 3년 중 하위 {g['score']:.0f}% 수준까지 내려왔다",
                ["점수는 적격 종목 전체 개인 5일 순매수대금÷거래대금의 직전 3년 백분위.", gauge_note],
                g["date"], "직전 750거래일", "위와 같음", "시장 개미 게이지", gauge_lim, "gauge")

    out = {"generated_from": {"backtest": B["generated_at"], "model": M["generated_at"]}, "verdict": verdict,
           "headline": headline, "stories": stories}
    js = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(DOCS, "signal_stories.js"), "w", encoding="utf-8").write("window.SIGNAL_STORIES=" + js + ";")
    json.dump(out, open(os.path.join(SIG, "stories.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 연구 묶음(화면용 축약)
    R = {"sample": B["sample"], "primary": B["primary"], "measures": {}, "fama_macbeth": B["fama_macbeth"],
         "double_sort": B["double_sort"], "regime": B["regime"], "periods": B["periods"], "streak": B["streak"],
         "war": B["war"], "investors": B["investors"], "dip_chase": B["dip_chase"], "trap": B["trap"],
         "conditions": B["conditions"], "industries": B["industries"], "lab": LAB,
         "model": {k: M[k] for k in ("selected_measure", "selection_rule", "cells", "control_cells", "horizons", "measure_comparison_h20_under", "market_gauge")},
         "multiple_testing": B["multiple_testing"], "extra": X}
    for k, v in B["measures"].items():
        R["measures"][k] = {"label": v["label"], "horizons": {h: {"deciles": [{kk: d.get(kk) for kk in ("n", "mean_exc", "median_exc", "p_exc_neg", "p_down", "mean_raw", "ci", "mean_exc_index", "mean_exc_sector")} for d in x["deciles"]],
                                                                   "tails": x["tails"], "spread": x["spread_top10_bot10"], "mono": x["monotonic_spearman"]}
                                                               for h, x in v["horizons"].items()}}
    js = json.dumps(R, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(DOCS, "signal_research.js"), "w", encoding="utf-8").write("window.SIGNAL_RESEARCH=" + js + ";")

    # 내려받기 CSV
    rows = []
    for k, v in B["measures"].items():
        for h, x in v["horizons"].items():
            for i, d in enumerate(x["deciles"]):
                rows.append({"measure": k, "label": v["label"], "horizon": int(h), "decile": i + 1, **{kk: d.get(kk) for kk in ("n", "days", "mean_raw", "median_raw", "p_down", "mean_exc", "median_exc", "p_exc_neg", "t", "p", "mean_exc_index", "mean_exc_sector")},
                             "ci_lo": (d.get("ci") or [None, None])[0], "ci_hi": (d.get("ci") or [None, None])[1]})
    pd.DataFrame(rows).to_csv(os.path.join(DL, "signal_deciles_by_measure.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame([{"year": y, **v} for y, v in P["by_year"].items()]).to_csv(os.path.join(DL, "primary_spread_by_year.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame([{**{k: c[k] for k in ("period", "regime", "market", "size")}, **{f"ind_{k}": v for k, v in c["ind_top10"].items() if k != "ci"},
                   "ind_q": c["ind_top10_q"], "ind_minus_frg": c["ind_minus_frg"]["spread"], "ind_minus_frg_t": c["ind_minus_frg"]["t"], "ind_minus_frg_q": c["ind_minus_frg_q"]} for c in cells]).to_csv(
        os.path.join(DL, "conditions_36cells.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(B["multiple_testing"]["tests"]).to_csv(os.path.join(DL, "multiple_testing.csv"), index=False, encoding="utf-8-sig")
    gh = os.path.join(SIG, "market_gauge_history.csv")
    if os.path.exists(gh):
        pd.read_csv(gh).to_csv(os.path.join(DL, "market_gauge_history.csv"), index=False, encoding="utf-8-sig")
    if TD:
        pd.DataFrame([{k: v for k, v in x.items() if k != "signal"} | {f"p_under20": x["signal"]["20"]["p_under"], "verdict20": x["signal"]["20"]["verdict"], "n20": x["signal"]["20"]["n"]} for x in TD["top_buy"]]).to_csv(
            os.path.join(DL, "today_top_buy.csv"), index=False, encoding="utf-8-sig")
    print(f"스토리 {len(stories)}건, 판정={verdict}")


if __name__ == "__main__":
    main()
