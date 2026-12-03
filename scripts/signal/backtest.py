"""
GAEMI SIGNAL — 실증 백테스트 (features.py 산출물 → data/signal/backtest_results.json)

평균은 '날짜별 포트폴리오 평균의 시계열 평균'(하루 1표), 유의성은 그 시계열의 Newey–West(시차=보유기간).
중앙값·하락확률은 종목-일 전체 표본 기준. 1차 검정은 docs/signal-preregistration.md 에 사전 등록.
"""
import os
import json
import math
import time
import numpy as np
import pandas as pd
from common import PANEL, OUT, HORIZONS, newey_west, pval_from_t, bh_fdr, rank_pct, r

t0 = time.time()
dates = np.load(os.path.join(PANEL, "dates.npy"), allow_pickle=True)
T = len(dates)
years = np.array([int(d[:4]) for d in dates])


def F(name):
    return np.load(os.path.join(PANEL, f"feat_{name}.npy"), mmap_mode="r")


elig = np.array(F("elig"))
MEASURES = {
    "m_amt5": "거래대금 대비 5일 누적 순매수 (1차 검정)",
    "m_abs1": "순매수액 절대 규모(1일)",
    "m_abs5": "순매수액 절대 규모(5일)",
    "m_mcap1": "시가총액 대비 순매수(1일)",
    "m_mcap5": "시가총액 대비 5일 누적 순매수",
    "m_mcap20": "시가총액 대비 20일 누적 순매수",
    "m_amt1": "거래대금 대비 순매수(1일)",
    "m_amt20": "거래대금 대비 20일 누적 순매수",
    "m_z60": "과거 60일 자기 순매수 대비 표준화 점수",
    "m_streak": "연속 순매수 일수",
    "m_div5": "외국인·기관과의 수급 괴리(5일)",
}
OTHERS = {"f_amt5": "외국인 거래대금 대비 5일", "o_amt5": "기관 거래대금 대비 5일"}

# ---------- 순위 캐시
RANK = {}
for k in list(MEASURES) + list(OTHERS) + ["ret5", "ret20", "logmcap", "logadv20", "vol20", "logturn20"]:
    p = os.path.join(PANEL, f"rank_{k}.npy")
    if not os.path.exists(p):
        np.save(p, rank_pct(np.array(F(k)), elig))
    RANK[k] = np.load(p, mmap_mode="r")
print(f"순위 계산 완료 {time.time()-t0:.0f}s", flush=True)

# ---------- 국면: 코스피 직전 60거래일 수익률 > 0 이면 상승장 (신호일 t 까지의 정보)
idx = pd.read_csv(os.path.join(PANEL, "index_levels.csv"))
k60 = idx["kospi"].values / pd.Series(idx["kospi"].values).shift(60).values - 1
regime_up = k60 > 0
PERIODS = {
    "all": (dates >= "2010-01-01"),
    "p2010s": (dates >= "2010-01-01") & (dates <= "2019-12-31"),
    "covid": (dates >= "2020-03-01") & (dates <= "2021-12-31"),
    "p2022": (dates >= "2022-01-01"),
}
PERIOD_LABEL = {"all": "전체", "p2010s": "2010~2019", "covid": "2020.3~2021 (동학개미)", "p2022": "2022~"}
base_rows = PERIODS["all"]

H_CACHE = {}


def H(h):
    if h not in H_CACHE:
        H_CACHE.clear()
        H_CACHE[h] = {k: np.array(F(f"{k}{h}")) for k in ("fwd", "exc", "exi", "exs")}
    return H_CACHE[h]


def daily_mean(V, m):
    c = m.sum(1)
    s = np.where(m, V, 0).sum(1, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0, s / c, np.nan), c


def stats(mask, h, rows=None):
    d = H(h)
    rows = base_rows if rows is None else (rows & base_rows)
    m = mask & np.isfinite(d["exc"]) & rows[:, None]
    n = int(m.sum())
    if n < 30:
        return {"n": n}
    de, c = daily_mean(d["exc"], m)
    dr, _ = daily_mean(d["fwd"], m)
    di, _ = daily_mean(d["exi"], m & np.isfinite(d["exi"]))
    ds, _ = daily_mean(d["exs"], m & np.isfinite(d["exs"]))
    mu, se, nd = newey_west(de, max(1, h))
    f = d["fwd"][m]
    e = d["exc"][m]
    t = mu / se if se and se > 0 else np.nan
    return {
        "n": n, "days": int(nd),
        "mean_raw": r(np.nanmean(dr)), "median_raw": r(np.median(f)), "p_down": r((f < 0).mean()),
        "mean_exc": r(mu), "median_exc": r(np.median(e)), "p_exc_neg": r((e < 0).mean()),
        "ci": [r(mu - 1.96 * se), r(mu + 1.96 * se)] if np.isfinite(se) else None,
        "t": r(t, 2), "p": r(pval_from_t(t), 5),
        "mean_exc_index": r(np.nanmean(di)), "mean_exc_sector": r(np.nanmean(ds)),
    }, de


def S(mask, h, rows=None):
    out = stats(mask, h, rows)
    return out[0] if isinstance(out, tuple) else out


def spread(mask_a, mask_b, h, rows=None):
    """일별 (A 평균 − B 평균) 초과수익 시계열의 Newey–West 검정."""
    d = H(h)
    rows = base_rows if rows is None else (rows & base_rows)
    ok = np.isfinite(d["exc"]) & rows[:, None]
    a, ca = daily_mean(d["exc"], mask_a & ok)
    b, cb = daily_mean(d["exc"], mask_b & ok)
    sp = a - b
    mu, se, nd = newey_west(sp, max(1, h))
    t = mu / se if se and se > 0 else np.nan
    return {"spread": r(mu), "ci": [r(mu - 1.96 * se), r(mu + 1.96 * se)] if np.isfinite(se) else None,
            "t": r(t, 2), "p": r(pval_from_t(t), 5), "days": int(nd)}, sp


RES = {"generated_at": time.strftime("%Y-%m-%d %H:%M"), "sample": {
    "start": str(dates[base_rows][0]), "end_signal": str(dates[-1]),
    "eligible_stock_days": int(elig[base_rows].sum()),
    "eligible_per_day_median": int(np.median(elig[base_rows].sum(1))),
}}
EXPLORATORY = []  # (경로, p) 다중검정 보정 대상


def deciles(rk):
    return [(rk > (i / 10)) & (rk <= ((i + 1) / 10)) for i in range(10)]


TAILS = [("top1", 0.99, None), ("top5", 0.95, None), ("top10", 0.90, None), ("top20", 0.80, None),
         ("bot20", None, 0.20), ("bot10", None, 0.10), ("bot5", None, 0.05), ("bot1", None, 0.01)]


def tail_mask(rk, lo, hi):
    return (rk > lo) if lo is not None else (rk <= hi)


# ================= 1. 1차 검정 =================
rk = np.array(RANK["m_amt5"])
top, bot = rk > 0.9, rk <= 0.1
prim, prim_series = spread(top, bot, 20)
RES["primary"] = {
    "spec": "개인 5일 누적 순매수대금/거래대금 최상위 10% − 최하위 10%, t+1 종가 진입 20거래일, 시장×시총5분위 대비 초과수익, NW(20)",
    **prim,
    "top10": S(top, 20), "bottom10": S(bot, 20),
}
# 진입 시점 민감도: 신호일 당일 종가 진입(실제로는 불가능)
f0 = np.array(F("fwd0_20"))
f0[~elig] = np.nan
a, _ = daily_mean(f0, top & np.isfinite(f0) & base_rows[:, None])
b, _ = daily_mean(f0, bot & np.isfinite(f0) & base_rows[:, None])
mu, se, _ = newey_west(a - b, 20)
RES["primary"]["same_day_close_entry_raw_spread"] = {"spread": r(mu), "t": r(mu / se, 2), "note": "신호일 당일 종가 진입(수급 공개 전이라 실제 매매 불가) 원수익률 차이 — 진입 지연의 영향 확인용"}
a, _ = daily_mean(H(20)["fwd"], top & np.isfinite(H(20)["fwd"]) & base_rows[:, None])
b, _ = daily_mean(H(20)["fwd"], bot & np.isfinite(H(20)["fwd"]) & base_rows[:, None])
mu, se, _ = newey_west(a - b, 20)
RES["primary"]["next_day_close_entry_raw_spread"] = {"spread": r(mu), "t": r(mu / se, 2)}
del f0
# 상장폐지 최악 가정 민감도(정리매매 가격이 없는 비자발적 상장폐지 = −100%)
fd = np.array(F("fwd20_dlworst"))
a, _ = daily_mean(fd, top & np.isfinite(fd) & base_rows[:, None])
b, _ = daily_mean(fd, bot & np.isfinite(fd) & base_rows[:, None])
mu, se, _ = newey_west(a - b, 20)
RES["primary"]["delisting_worst_case_raw_spread"] = {"spread": r(mu), "t": r(mu / se, 2)}
for nm_, rows_ in (("since_2023", dates >= "2023-01-01"),):
    mu, se, _ = newey_west((a - b)[rows_], 20)
    RES["primary"][f"delisting_worst_case_raw_spread_{nm_}"] = {"spread": r(mu), "t": r(mu / se, 2)}
del fd
# 개인 강도 10분위별 평균 회전율·시총·직전 20일 수익률(분위 구성 특성)
chars = {}
for cn in ("logturn20", "logmcap", "ret20", "vol20"):
    X_ = np.array(F(cn))
    chars[cn] = [r(float(np.nanmean(np.where(m_, X_, np.nan)[base_rows])), 4) for m_ in [(rk > i / 10) & (rk <= (i + 1) / 10) for i in range(10)]]
    del X_
RES["primary"]["decile_characteristics"] = chars
# 거래비용: 매수 0.015% + 매도 0.015% 수수료 + 매도 거래세(2010~2019 0.3%, 이후 단계 인하 → 보수적으로 0.25% 적용) 왕복 약 0.3%
RES["primary"]["cost_note"] = "롱(상위)·숏(하위) 각각 왕복 약 0.3% 비용을 가정하면 20일 스프레드에서 약 0.6%p 차감(공매도 제약으로 숏은 실제로 어려움)"
# 연도별
ys = {}
for y in range(2010, years.max() + 1):
    m = (years == y)
    mu, se, nd = newey_west(prim_series[m], 20)
    ys[str(y)] = {"spread": r(mu), "t": r(mu / se, 2) if se else None, "days": nd}
RES["primary"]["by_year"] = ys
print(f"1차 검정 {RES['primary']['spread']} t={RES['primary']['t']} ({time.time()-t0:.0f}s)", flush=True)

# ================= 2. 강도 산식별 비교 =================
RES["measures"] = {mk: {"label": label, "horizons": {}} for mk, label in MEASURES.items()}
for h in HORIZONS:
  for mk, label in MEASURES.items():
    rk = RANK[mk]
    block = RES["measures"][mk]
    if True:
        dec = [S(m_, h) for m_ in deciles(rk)]
        tails = {nm: S(tail_mask(rk, lo, hi), h) for nm, lo, hi in TAILS}
        sp, _ = spread(rk > 0.9, rk <= 0.1, h)
        # 단조성: 10분위 평균 초과수익의 스피어만 상관
        mus = [d_.get("mean_exc") for d_ in dec]
        mono = pd.Series(mus).corr(pd.Series(range(10)), method="spearman") if all(m is not None for m in mus) else None
        block["horizons"][str(h)] = {"deciles": dec, "tails": tails, "spread_top10_bot10": sp, "monotonic_spearman": r(mono, 3)}
        if not (mk == "m_amt5" and h == 20):
            EXPLORATORY.append((f"measures.{mk}.h{h}", sp.get("p")))
  print(f"  강도 산식 비교 h={h} 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 3. 통제: Fama–MacBeth =================
ind_ids = None
meta = pd.read_csv(os.path.join(PANEL, "meta.csv"), dtype={"Code": str})
inds = meta["Industry"].fillna("미분류").values
uniq = {v: i for i, v in enumerate(sorted(set(inds)))}
ind_id = np.array([uniq[v] for v in inds])
XN = ["m_amt5", "f_amt5", "o_amt5", "ret5", "ret20", "logmcap", "logadv20", "vol20", "logturn20"]
XL = {"m_amt5": "개인 강도", "f_amt5": "외국인 강도", "o_amt5": "기관 강도", "ret5": "직전 5일 수익률",
      "ret20": "직전 20일 수익률", "logmcap": "시가총액(로그)", "logadv20": "거래대금(로그)", "vol20": "20일 변동성", "logturn20": "회전율(거래대금/시총)"}


def fama_macbeth(h, xs, step=5):
    d = H(h)
    Rk = {k: RANK[k] for k in xs}
    coefs = []
    for t in range(60, T, step):
        if not base_rows[t]:
            continue
        y = d["exc"][t]
        X = np.column_stack([np.asarray(Rk[k][t], dtype=np.float64) - 0.5 for k in xs])
        ok = np.isfinite(y) & np.isfinite(X).all(1)
        if ok.sum() < 200:
            continue
        yy, XX, g = y[ok].astype(np.float64), X[ok], ind_id[ok]
        # 업종 고정효과: 업종 내 평균 차감
        cnt = np.bincount(g, minlength=len(uniq)).astype(float)
        cnt[cnt == 0] = 1
        yy = yy - (np.bincount(g, yy, minlength=len(uniq)) / cnt)[g]
        XX = XX - np.column_stack([(np.bincount(g, XX[:, j], minlength=len(uniq)) / cnt)[g] for j in range(XX.shape[1])])
        b, *_ = np.linalg.lstsq(XX, yy, rcond=None)
        coefs.append(b)
    C = np.array(coefs)
    lag = max(1, math.ceil(h / step))
    out = {}
    for j, k in enumerate(xs):
        mu, se, n = newey_west(C[:, j], lag)
        t = mu / se if se else np.nan
        out[k] = {"label": XL[k], "coef": r(mu), "t": r(t, 2), "p": r(pval_from_t(t), 5), "n_cross_sections": n}
    return out


RES["fama_macbeth"] = {"note": "종속변수: 시장×시총5분위 대비 초과수익. 설명변수: 날짜별 백분위 순위(−0.5~+0.5) → 계수 = 최하위→최상위 이동 시 초과수익 차이. 업종 고정효과, 5거래일 간격 횡단면, NW 시차=ceil(h/5)."}
for h in (5, 20, 60):
    RES["fama_macbeth"][str(h)] = {"ind_only": fama_macbeth(h, ["m_amt5"]), "full": fama_macbeth(h, XN)}
    p_ = RES["fama_macbeth"][str(h)]["full"]["m_amt5"]["p"]
    EXPLORATORY.append((f"fama_macbeth.h{h}.full.m_amt5", p_))
print(f"FM 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 4. 이중 정렬 =================
rk = np.array(RANK["m_amt5"])
RES["double_sort"] = {}
for ctrl, lab in (("ret20", "직전 20일 수익률"), ("ret5", "직전 5일 수익률"), ("logmcap", "시가총액"), ("vol20", "변동성"), ("logadv20", "거래대금"), ("logturn20", "회전율")):
    c = np.array(RANK[ctrl])
    rows_ = []
    series = []
    for q in range(5):
        cm = (c > q / 5) & (c <= (q + 1) / 5)
        # 통제 분위 안에서 다시 순위
        rr = rank_pct(np.array(F("m_amt5")), elig & cm)
        sp, ser = spread(rr > 0.9, rr <= 0.1, 20)
        series.append(ser)
        rows_.append({"quintile": q + 1, **sp, "top10": S(rr > 0.9, 20), "bottom10": S(rr <= 0.1, 20)})
        del rr
    avg = np.nanmean(np.vstack(series), axis=0)
    mu, se, nd = newey_west(avg, 20)
    t = mu / se
    RES["double_sort"][ctrl] = {"label": lab, "by_quintile": rows_, "average_spread": {"spread": r(mu), "t": r(t, 2), "p": r(pval_from_t(t), 5)}}
    EXPLORATORY.append((f"double_sort.{ctrl}", pval_from_t(t)))
print(f"이중 정렬 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 5. 국면·기간 =================
RES["regime"] = {}
for nm, rows in (("up", regime_up), ("down", ~regime_up & np.isfinite(k60))):
    RES["regime"][nm] = {}
    for h in (5, 20, 60):
        sp, _ = spread(top, bot, h, rows)
        RES["regime"][nm][str(h)] = {**sp, "top10": S(top, h, rows), "bottom10": S(bot, h, rows)}
        EXPLORATORY.append((f"regime.{nm}.h{h}", sp.get("p")))
RES["regime"]["definition"] = "신호일 기준 코스피 직전 60거래일 수익률 > 0 이면 상승장, 아니면 하락장"
RES["periods"] = {}
for pk, rows in PERIODS.items():
    RES["periods"][pk] = {"label": PERIOD_LABEL[pk]}
    for h in (5, 20, 60):
        sp, _ = spread(top, bot, h, rows)
        RES["periods"][pk][str(h)] = {**sp, "top10": S(top, h, rows), "bottom10": S(bot, h, rows)}
        if pk != "all":
            EXPLORATORY.append((f"periods.{pk}.h{h}", sp.get("p")))
print(f"국면 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 6. 연속 순매수 =================
st = np.array(F("m_streak"))
RES["streak"] = {}
for nm, m_ in (("buy10", st >= 10), ("buy5", st >= 5), ("buy3", st >= 3), ("sell3", st <= -3), ("sell5", st <= -5), ("sell10", st <= -10)):
    RES["streak"][nm] = {str(h): S(m_ & elig, h) for h in (5, 20, 60)}
    if nm in ("buy10", "buy5"):
        EXPLORATORY.append((f"streak.{nm}.h20", RES["streak"][nm]["20"].get("p")))
del st

# ================= 7. 수급 대결 (GAEMI WAR) =================
rf, ro = np.array(RANK["f_amt5"]), np.array(RANK["o_amt5"])
WAR = {
    "ind_buy_frg_sell": ("개인 매수 vs 외국인 매도", (rk > 0.8) & (rf <= 0.2), "개인"),
    "frg_buy_ind_sell": ("외국인 매수 vs 개인 매도", (rf > 0.8) & (rk <= 0.2), "외국인"),
    "ind_buy_org_sell": ("개인 매수 vs 기관 매도", (rk > 0.8) & (ro <= 0.2), "개인"),
    "org_buy_ind_sell": ("기관 매수 vs 개인 매도", (ro > 0.8) & (rk <= 0.2), "기관"),
    "ind_buy_both_sell": ("개인 매수 vs 외국인·기관 동반 매도", (rk > 0.8) & (rf <= 0.3) & (ro <= 0.3), "개인"),
}
RES["war"] = {"definition": "거래대금 대비 5일 순매수 순위 상위 20%(매수 측) vs 하위 20%(매도 측). 매수 측 승리 = 이후 초과수익 > 0"}
for k, (lab, m_, buyer) in WAR.items():
    RES["war"][k] = {"label": lab, "buyer": buyer}
    for h in (5, 20, 60):
        s_ = S(m_, h)
        s_["buyer_win_rate"] = r(1 - s_["p_exc_neg"]) if s_.get("p_exc_neg") is not None else None
        RES["war"][k][str(h)] = s_
        EXPLORATORY.append((f"war.{k}.h{h}", s_.get("p")))
# 투자 주체별 성적: 각자 강도 상위 10% 종목의 이후 초과수익과 승률(연도별)
RES["investors"] = {}
for k, rr_, lab in (("ind", rk, "개인"), ("frg", rf, "외국인"), ("org", ro, "기관")):
    m_ = rr_ > 0.9
    blk = {"label": lab}
    for h in (5, 20, 60):
        blk[str(h)] = S(m_, h)
    d = H(20)
    by = {}
    for y in range(2010, years.max() + 1):
        rows = years == y
        mm = m_ & np.isfinite(d["exc"]) & rows[:, None]
        e = d["exc"][mm]
        if len(e) > 100:
            de, _ = daily_mean(d["exc"], mm)
            by[str(y)] = {"win_rate": r((e > 0).mean()), "mean_exc": r(np.nanmean(de)), "n": int(len(e))}
    blk["by_year_20d"] = by
    RES["investors"][k] = blk
print(f"수급 대결 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 8. 급락 저가매수 / 급등 추격매수 / GAEMI TRAP =================
r5 = np.array(F("ret5"))
RES["dip_chase"] = {}
for nm, cond, lab in (("crash", r5 <= -0.15, "5일 −15% 이하 급락"), ("surge", r5 >= 0.15, "5일 +15% 이상 급등")):
    RES["dip_chase"][nm] = {"label": lab}
    for sub, m_ in (("all", cond & elig), ("ind_buy_top10", cond & (rk > 0.9)), ("ind_sell_bot10", cond & (rk <= 0.1))):
        RES["dip_chase"][nm][sub] = {str(h): S(m_, h) for h in (5, 20, 60)}
    for h in (5, 20, 60):
        sp, _ = spread(cond & (rk > 0.9), cond & elig, h)
        RES["dip_chase"][nm][f"buy_vs_all_{h}"] = sp
        EXPLORATORY.append((f"dip_chase.{nm}.h{h}", sp.get("p")))
TRAP = {
    "chase": ("추격매수형", "주가 상승 + 개인 순매수", (r5 >= 0.05) & (rk > 0.8)),
    "dip": ("저가매수형", "주가 하락 + 개인 순매수", (r5 <= -0.05) & (rk > 0.8)),
    "profit": ("차익실현형", "주가 상승 + 개인 순매도", (r5 >= 0.05) & (rk <= 0.2)),
    "stoploss": ("손절매형", "주가 하락 + 개인 순매도", (r5 <= -0.05) & (rk <= 0.2)),
}
RES["trap"] = {"definition": "직전 5거래일 수익률 ±5% 이상 + 거래대금 대비 5일 개인 순매수 순위 상위/하위 20%. 실제 매입단가·보유는 알 수 없는 매매 패턴 기준 추정 분류"}
for k, (lab, desc, m_) in TRAP.items():
    RES["trap"][k] = {"label": lab, "desc": desc, **{str(h): S(m_, h) for h in (1, 5, 20, 60)}}
del r5
print(f"TRAP 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 9. 개미가 이기는 조건 탐색 =================
sg = np.array(F("size_grp"))
size_t = np.where(sg < 0, -1, np.where(sg % 5 <= 1, 0, np.where(sg % 5 == 2, 1, 2)))
is_k = sg < 5
CELLS = []
for pk in ("p2010s", "covid", "p2022"):
    for rn, rrows in (("상승장", regime_up), ("하락장", ~regime_up)):
        for mn, mm in (("코스피", is_k), ("코스닥", ~is_k)):
            for si, sn in enumerate(("소형", "중형", "대형")):
                rows = PERIODS[pk] & rrows
                cell = mm & (size_t == si)
                s_ind = S(top & cell, 20, rows)
                s_frg = S((rf > 0.9) & cell, 20, rows)
                sp, _ = spread(top & cell, (rf > 0.9) & cell, 20, rows)
                CELLS.append({"period": PERIOD_LABEL[pk], "regime": rn, "market": mn, "size": sn,
                              "ind_top10": s_ind, "frg_top10_mean_exc": s_frg.get("mean_exc"),
                              "ind_minus_frg": sp})
p_cells = [c["ind_top10"].get("p") for c in CELLS]
q_cells = bh_fdr(p_cells)
p2 = [c["ind_minus_frg"].get("p") for c in CELLS]
q2 = bh_fdr(p2)
for c, q, qq in zip(CELLS, q_cells, q2):
    c["ind_top10_q"] = r(q, 4)
    c["ind_minus_frg_q"] = r(qq, 4)
RES["conditions"] = {"note": "개인 강도 상위 10% 의 20일 초과수익을 기간×국면×시장×규모 36개 칸에서 검정, BH-FDR 보정 q값 함께 표기", "cells": CELLS}
# 업종별
d = H(20)
ind_rows = []
G = np.broadcast_to(ind_id[None, :], elig.shape)
for nm, gi in uniq.items():
    cell = (ind_id == gi)[None, :]
    if (top & cell).sum() < 3000:
        continue
    s_ = S(top & cell, 20)
    ind_rows.append({"industry": nm, **s_})
qs = bh_fdr([x.get("p") for x in ind_rows])
for x, q in zip(ind_rows, qs):
    x["q"] = r(q, 4)
RES["industries"] = sorted(ind_rows, key=lambda x: (x.get("mean_exc") or 0))
print(f"조건 탐색 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 10. SIGNAL LAB 인터랙티브 격자 =================
LAB = {}
DEC_RK = deciles(rk)
for h in (5, 20, 60):
  for pk, prow in PERIODS.items():
    for rn, rrows in (("all", np.ones(T, bool)), ("up", regime_up), ("down", ~regime_up)):
        for mn, mm in (("all", None), ("kospi", is_k), ("kosdaq", ~is_k)):
            key = f"{pk}|{rn}|{mn}"
            LAB.setdefault(key, {})
            if True:
                decs = []
                for m_ in DEC_RK:
                    mmask = m_ if mm is None else (m_ & mm)
                    s_ = S(mmask, h, prow & rrows)
                    decs.append({k_: s_.get(k_) for k_ in ("n", "mean_exc", "p_exc_neg", "p_down", "mean_raw", "ci")})
                LAB[key][str(h)] = decs
RES["lab_grid_note"] = "기간(전체/2010s/동학개미/2022~) × 국면(전체/상승/하락) × 시장(전체/코스피/코스닥) × 보유기간(5/20/60) × 개인 강도 10분위"
json.dump(LAB, open(os.path.join(OUT, "lab_grid.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"LAB 격자 완료 ({time.time()-t0:.0f}s)", flush=True)

# ================= 다중검정 보정 =================
names = [e[0] for e in EXPLORATORY]
qv = bh_fdr([e[1] for e in EXPLORATORY])
RES["multiple_testing"] = {"method": "Benjamini–Hochberg FDR", "n_tests": len(names),
                           "tests": [{"test": n, "p": r(p, 5), "q": r(q, 5)} for n, (_, p), q in zip(names, EXPLORATORY, qv)]}

json.dump(RES, open(os.path.join(OUT, "backtest_results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"저장 완료 {time.time()-t0:.0f}s")
