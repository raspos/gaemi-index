"""
GAEMI SIGNAL — 유사 수급 사례 모형과 워크포워드 검증

종목 신호 = 같은 칸(개인 강도 10분위 × 직전 20일 수익률 3분위 × 시총 3분위 × 시장)에 속했던
과거 사례들의 이후 성과(하락 확률, 시장 대비 부진 확률, 평균 초과수익).

검증: 신호일 t 의 예측에는 t 시점까지 결과가 확정된 사례(신호일 ≤ t−1−h)만 쓴다(매일 갱신되는 확장 창).
비교 기준: ① 전체 기저율 ② '통제 칸'(수급 정보 없이 수익률·규모·시장만) — 수급이 더해 주는 정보가 있는지가 핵심.
지표: Brier 점수, 통제 칸 대비 개선율(skill), 연도별 개선율, 보정(calibration).

산출: data/signal/model_eval.json, data/signal/signal_table.json(실서비스 조회표), data/signal/market_gauge.json
"""
import os
import json
import math
import time
import numpy as np
import pandas as pd
from common import PANEL, OUT, newey_west, pval_from_t, wilson, r

t0 = time.time()
dates = np.load(os.path.join(PANEL, "dates.npy"), allow_pickle=True)
T = len(dates)
years = np.array([int(d[:4]) for d in dates])
EVAL_START = int(np.searchsorted(dates, "2013-01-01"))
ALPHA = 200.0  # 칸 추정치를 통제 칸 쪽으로 당기는 강도(가상 표본 수)


def F(name):
    return np.load(os.path.join(PANEL, f"feat_{name}.npy"), mmap_mode="r")


def RK(name):
    return np.load(os.path.join(PANEL, f"rank_{name}.npy"), mmap_mode="r")


elig = np.array(F("elig"))
sg = np.array(F("size_grp"))
size_t = np.where(sg % 5 <= 1, 0, np.where(sg % 5 == 2, 1, 2)).astype(np.int16)
mkt = (sg >= 5).astype(np.int16)  # 0 코스피 1 코스닥
r20 = np.array(RK("ret20"))
ret_t = np.clip(np.ceil(np.nan_to_num(r20, nan=0.0) * 3) - 1, 0, 2).astype(np.int16)
tv = np.array(RK("logturn20"))
turn_t = np.clip(np.ceil(np.nan_to_num(tv, nan=0.0) * 3) - 1, 0, 2).astype(np.int16)
ctrl_id = (ret_t * 18 + turn_t * 6 + size_t * 2 + mkt).astype(np.int16)  # 0..53
base_ok = elig & (sg >= 0) & np.isfinite(r20) & np.isfinite(tv)
del r20, sg, tv
NC = 54
RECENT = int(np.searchsorted(dates, "2018-01-01"))


def decile_of(rank):
    return np.clip(np.ceil(np.nan_to_num(rank, nan=0.0) * 10) - 1, 0, 9).astype(np.int16)


def per_day_cells(cell, ok, y, ncell):
    """날짜별·칸별 표본 수와 사건 수. 반환 (T×ncell) n, k"""
    n = np.zeros((T, ncell), dtype=np.float64)
    k = np.zeros((T, ncell), dtype=np.float64)
    for t in range(T):
        m = ok[t]
        if not m.any():
            continue
        c = cell[t][m]
        n[t] = np.bincount(c, minlength=ncell)
        k[t] = np.bincount(c, weights=y[t][m], minlength=ncell)
    return n, k


def walk_forward(n_full, k_full, n_ctl, k_ctl, h, full_to_ctl):
    """매일 갱신 확장 창 예측의 Brier 점수(전체 기저율·통제 칸·전체 칸)."""
    cn_f, ck_f = np.cumsum(n_full, 0), np.cumsum(k_full, 0)
    cn_c, ck_c = np.cumsum(n_ctl, 0), np.cumsum(k_ctl, 0)
    rows = []
    calib = np.zeros((10, 3))  # 예측 p 구간별 n, 예측 합, 실제 합
    for t in range(EVAL_START, T - 1 - h):
        s = t - 1 - h  # 결과가 확정된 마지막 신호일
        if s < 250:
            continue
        nt, kt = n_full[t], k_full[t]
        if nt.sum() == 0:
            continue
        Nb, Kb = cn_c[s].sum(), ck_c[s].sum()
        pb = Kb / Nb
        pc = np.where(cn_c[s] > 0, ck_c[s] / np.maximum(cn_c[s], 1), pb)
        pc_full = pc[full_to_ctl]
        pf = (ck_f[s] + ALPHA * pc_full) / (cn_f[s] + ALPHA)

        def brier(p):
            return float((nt * p * p - 2 * p * kt + kt).sum())

        ntot = nt.sum()
        rows.append((t, ntot, brier(np.full_like(pf, pb)), brier(pc_full), brier(pf)))
        b = np.clip((pf * 10).astype(int), 0, 9)
        np.add.at(calib, b, np.column_stack([nt, nt * pf, kt]))
    R = pd.DataFrame(rows, columns=["t", "n", "b_base", "b_ctrl", "b_full"])
    R["year"] = years[R["t"].values]
    tot = R[["n", "b_base", "b_ctrl", "b_full"]].sum()
    out = {
        "eval_start": str(dates[EVAL_START]), "eval_days": int(len(R)), "eval_obs": int(tot["n"]),
        "brier_base": r(tot["b_base"] / tot["n"], 5), "brier_ctrl": r(tot["b_ctrl"] / tot["n"], 5),
        "brier_full": r(tot["b_full"] / tot["n"], 5),
        "skill_vs_ctrl_pct": r(100 * (1 - tot["b_full"] / tot["b_ctrl"]), 3),
        "skill_vs_base_pct": r(100 * (1 - tot["b_full"] / tot["b_base"]), 3),
        "ctrl_skill_vs_base_pct": r(100 * (1 - tot["b_ctrl"] / tot["b_base"]), 3),
    }
    # 일별 개선분의 유의성(NW, 시차 h)
    d = (R["b_ctrl"] - R["b_full"]) / R["n"]
    mu, se, _ = newey_west(d.values, max(1, h))
    out["daily_improvement_t"] = r(mu / se, 2) if se else None
    by = R.groupby("year")[["n", "b_ctrl", "b_full", "b_base"]].sum()
    out["by_year_skill_vs_ctrl_pct"] = {str(y): r(100 * (1 - v.b_full / v.b_ctrl), 3) for y, v in by.iterrows()}
    out["years_positive"] = int(sum(1 for y, v in by.iterrows() if v.b_full < v.b_ctrl))
    out["years_total"] = int(len(by))
    out["calibration"] = [{"bin": f"{i*10}~{i*10+10}%", "n": int(c[0]), "pred": r(c[1] / c[0], 4) if c[0] else None,
                           "actual": r(c[2] / c[0], 4) if c[0] else None} for i, c in enumerate(calib)]
    return out


RES = {"generated_at": time.strftime("%Y-%m-%d %H:%M"), "alpha_shrink": ALPHA,
       "cells": "개인 강도 10분위 × 직전 20일 수익률 3분위 × 회전율 3분위 × 시총 3분위(시장 내 5분위 1-2/3/4-5) × 시장 = 540칸",
       "control_cells": "직전 20일 수익률 3분위 × 회전율 3분위 × 시총 3분위 × 시장 = 54칸 (수급 정보 없음)",
       "table_window": "조회표(실서비스 확률·판정)는 2018-01 이후 신호만 사용 — 효과가 약해진 최근 시장을 반영"}

# ---------- 1) 강도 산식 비교 (h=20, 시장 대비 부진)
MEASURES = ["m_amt5", "m_abs1", "m_abs5", "m_mcap1", "m_mcap5", "m_mcap20", "m_amt1", "m_amt20", "m_z60", "m_streak", "m_div5"]
exc20 = np.array(F("exc20"))
y_under20 = (exc20 < 0).astype(np.float64)
ok20 = base_ok & np.isfinite(exc20)
n_c, k_c = per_day_cells(ctrl_id, ok20, y_under20, NC)
cmp_ = {}
for mk in MEASURES:
    dec = decile_of(np.array(RK(mk)))
    cell = (dec * NC + ctrl_id).astype(np.int16)
    n_f, k_f = per_day_cells(cell, ok20, y_under20, 10 * NC)
    full_to_ctl = np.arange(10 * NC) % NC
    cmp_[mk] = walk_forward(n_f, k_f, n_c, k_c, 20, full_to_ctl)
    print(f"  {mk}: skill vs ctrl {cmp_[mk]['skill_vs_ctrl_pct']}% ({time.time()-t0:.0f}s)", flush=True)
    del dec, cell
RES["measure_comparison_h20_under"] = cmp_
best = max(MEASURES, key=lambda m: cmp_[m]["skill_vs_ctrl_pct"] or -1e9)
RES["selected_measure"] = best
RES["selection_rule"] = "h=20 시장 대비 부진 확률의 표본 외 Brier 개선율(통제 칸 대비)이 가장 큰 강도 산식"
del exc20, y_under20

# ---------- 2) 선택 산식으로 보유기간·목표별 평가 + 실서비스 조회표
dec = decile_of(np.array(RK(best)))
cell = (dec * NC + ctrl_id).astype(np.int16)
full_to_ctl = np.arange(10 * NC) % NC
TABLE = {"measure": best, "data_through_signal": None, "horizons": {}}
RES["horizons"] = {}
for h in (5, 20, 60):
    fwd = np.array(F(f"fwd{h}"))
    exc = np.array(F(f"exc{h}"))
    ok = base_ok & np.isfinite(exc) & np.isfinite(fwd)
    RES["horizons"][str(h)] = {}
    tab = {}
    for tgt, y in (("down", (fwd < 0).astype(np.float64)), ("under", (exc < 0).astype(np.float64))):
        n_f, k_f = per_day_cells(cell, ok, y, 10 * NC)
        n_cc, k_cc = per_day_cells(ctrl_id, ok, y, NC)
        RES["horizons"][str(h)][tgt] = walk_forward(n_f, k_f, n_cc, k_cc, h, full_to_ctl)
        # 조회표: 결과가 확정된 전체 사례
        last_s = T - 1 - 1 - h
        Nf, Kf = n_f[RECENT: last_s + 1].sum(0), k_f[RECENT: last_s + 1].sum(0)
        Ncc, Kcc = n_cc[RECENT: last_s + 1].sum(0), k_cc[RECENT: last_s + 1].sum(0)
        Nall = n_f[: last_s + 1].sum(0)
        pc = Kcc / np.maximum(Ncc, 1)
        # 칸 − 통제 칸 차이의 일별 시계열 NW 검정(같은 날 사례끼리 묶어 군집 보정)
        with np.errstate(invalid="ignore", divide="ignore"):
            dm_f = k_f / n_f
            dm_c = (k_cc / n_cc)[:, full_to_ctl]
        diff_t = []
        for c in range(10 * NC):
            d = dm_f[RECENT: last_s + 1, c] - dm_c[RECENT: last_s + 1, c]
            mu, se, nd = newey_west(d, max(1, h))
            diff_t.append((mu, se, nd))
        tab[tgt] = {"n": Nf, "k": Kf, "pc": pc, "diff": diff_t, "n_all": Nall}
        TABLE["data_through_signal"] = str(dates[last_s])
    # 평균 초과수익(칸별) 과 NW CI
    with np.errstate(invalid="ignore"):
        e0 = np.where(ok, exc, 0.0).astype(np.float64)
    S = np.zeros((T, 10 * NC)); C = np.zeros((T, 10 * NC))
    for t in range(T):
        m = ok[t]
        if m.any():
            S[t] = np.bincount(cell[t][m], weights=e0[t][m], minlength=10 * NC)
            C[t] = np.bincount(cell[t][m], minlength=10 * NC)
    last_s = T - 2 - h
    cells_out = []
    for c in range(10 * NC):
        with np.errstate(invalid="ignore", divide="ignore"):
            dmean = S[RECENT: last_s + 1, c] / C[RECENT: last_s + 1, c]
        mu, se, nd = newey_west(dmean, max(1, h))
        dn = tab["down"]; un = tab["under"]
        n = int(dn["n"][c])
        pdn = (dn["k"][c] + ALPHA * dn["pc"][c % NC]) / (dn["n"][c] + ALPHA)
        pun = (un["k"][c] + ALPHA * un["pc"][c % NC]) / (un["n"][c] + ALPHA)
        mu_d, se_d, _ = un["diff"][c]
        pd_ = pval_from_t(mu_d / se_d) if se_d == se_d and se_d else np.nan
        cells_out.append({
            "n": n, "n_since_2010": int(dn["n_all"][c]), "days": int(nd), "p_diff": pd_,
            "p_down": r(pdn, 4), "p_down_ci": [r(x, 4) for x in wilson(dn["k"][c], max(n, 1))],
            "p_under": r(pun, 4), "p_under_ci": [r(x, 4) for x in wilson(un["k"][c], max(n, 1))],
            "p_under_ctrl": r(un["pc"][c % NC], 4),
            "under_minus_ctrl": r(mu_d, 4), "under_minus_ctrl_ci": [r(mu_d - 1.96 * se_d, 4), r(mu_d + 1.96 * se_d, 4)] if se_d == se_d and se_d else None,
            "mean_exc": r(mu, 4), "mean_exc_ci": [r(mu - 1.96 * se, 4), r(mu + 1.96 * se, 4)] if se == se and se else None,
        })
    from common import bh_fdr
    qs = bh_fdr([x["p_diff"] for x in cells_out])
    for x, q in zip(cells_out, qs):
        x["q_diff"] = r(q, 4)
        x["p_diff"] = r(x["p_diff"], 5)
    TABLE["horizons"][str(h)] = cells_out
    del fwd, exc, ok, S, C, e0
    print(f"  h={h} 평가·조회표 완료 ({time.time()-t0:.0f}s)", flush=True)

# 신호 판정 규칙(조회표에 적용)
TABLE["rules"] = {
    "min_n": 300,
    "verdict": "2018년 이후 사례 n<300 → 판단 유보 / 표본 외 개선율이 0 이하 → 신호 없음 / 칸−통제칸 부진확률 차이의 BH-FDR q≥0.05(540칸 보정) → 신호 없음 / 차이>0 → 하락 위험 / 차이<0 → 상대 우위",
    "oos_skill_under": {h: RES["horizons"][h]["under"]["skill_vs_ctrl_pct"] for h in RES["horizons"]},
    "score": "GAEMI SIGNAL 점수 = 20거래일 시장 대비 부진 확률 추정치 × 100 (50=반반, 칸 추정치를 통제 칸 쪽으로 가상표본 200개만큼 축소)",
}
TABLE["cell_index"] = "cell = 강도10분위(0~9)*54 + 수익률3분위(0~2)*18 + 회전율3분위(0~2)*6 + 시총3분위(0~2)*2 + 시장(0 코스피,1 코스닥)"
json.dump(TABLE, open(os.path.join(OUT, "signal_table.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# ---------- 3) 시장 전체 개미 수급 게이지
ind = np.load(os.path.join(PANEL, "wide_ind.npy"), mmap_mode="r")
amt = np.load(os.path.join(PANEL, "wide_amount.npy"), mmap_mode="r")
agg_i = np.array([np.nansum(np.where(elig[t], ind[t], 0)) for t in range(T)])
agg_a = np.array([np.nansum(np.where(elig[t], amt[t], 0)) for t in range(T)])
s5 = pd.Series(agg_i).rolling(5).sum() / pd.Series(agg_a).rolling(5).sum()
# 0~100 점수: 과거 3년(최소 1년) 대비 백분위 — 그날까지의 정보만 사용
score = s5.rolling(750, min_periods=250).apply(lambda x: (x[:-1] < x[-1]).mean() * 100 if len(x) > 1 else np.nan, raw=True)
idx = pd.read_csv(os.path.join(PANEL, "index_levels.csv"))
gauge = {"definition": "적격 종목 전체의 개인 5일 순매수대금 합 ÷ 5일 거래대금 합. 점수 = 직전 3년(최소 1년) 분포에서의 백분위(0~100)", "tests": {}}
fwd20m = np.array(F("fwd20"))
ew = np.array([np.nanmean(fwd20m[t]) if np.isfinite(fwd20m[t]).any() else np.nan for t in range(T)])
del fwd20m
for nm, series in (("kospi", idx["kospi"].values), ("kosdaq", idx["kosdaq"].values), ("equal_weight", None)):
    for h in (5, 20, 60):
        if series is not None:
            fr = np.full(T, np.nan)
            fr[: T - 1 - h] = series[1 + h:] / series[1:T - h] - 1
        else:
            if h != 20:
                continue
            fr = ew
        sc = score.values
        ok = np.isfinite(sc) & np.isfinite(fr) & (np.arange(T) >= EVAL_START)
        # 점수 5구간별 평균 이후 수익률
        bins = {}
        for lo in range(0, 100, 20):
            m = ok & (sc >= lo) & (sc < lo + 20 if lo < 80 else sc <= 100)
            if m.sum() > 20:
                mu, se, nd = newey_west(fr[m], max(1, h))
                bins[f"{lo}-{lo+20}"] = {"mean": r(mu), "p_down": r((fr[m] < 0).mean()), "days": int(m.sum())}
        # 상위 20% − 하위 20% 차이
        hi, lo_ = ok & (sc >= 80), ok & (sc < 20)
        # 회귀: 이후 수익률 ~ (점수−50)/100, NW
        x = (sc[ok] - 50) / 100
        yv = fr[ok]
        b = np.cov(x, yv)[0, 1] / np.var(x)
        resid_mu = yv - yv.mean() - b * (x - x.mean())
        # NW 기울기 표준오차
        xc = x - x.mean()
        u = xc * resid_mu
        L = max(1, h)
        S0 = u @ u
        for l in range(1, L + 1):
            S0 += 2 * (1 - l / (L + 1)) * (u[l:] @ u[:-l])
        se_b = math.sqrt(S0) / (xc @ xc)
        gauge["tests"][f"{nm}_{h}"] = {"bins": bins, "slope_per_100pt": r(b), "t": r(b / se_b, 2), "p": r(pval_from_t(b / se_b), 5),
                                       "hi_minus_lo": r(fr[hi].mean() - fr[lo_].mean()) if hi.sum() and lo_.sum() else None}
hist = pd.DataFrame({"date": dates, "intensity5": s5.values, "score": score.values,
                     "kospi": idx["kospi"].values, "kosdaq": idx["kosdaq"].values}).dropna(subset=["score"])
hist.to_csv(os.path.join(OUT, "market_gauge_history.csv"), index=False)
gauge["latest"] = {"date": str(hist["date"].iloc[-1]), "score": r(hist["score"].iloc[-1], 1), "intensity5": r(hist["intensity5"].iloc[-1], 5)}
RES["market_gauge"] = gauge
json.dump(RES, open(os.path.join(OUT, "model_eval.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"완료 ({time.time()-t0:.0f}s) 선택 산식={best}")
