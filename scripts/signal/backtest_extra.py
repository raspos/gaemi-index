"""
GAEMI SIGNAL — 추가 분석 (data/signal/backtest_extra.json)

1) 매수·매도 효과 분리: 상위 10% − 중간(5·6분위), 중간 − 하위 10%, 각 분위의 절대 초과수익
2) 투자 주체 비교: 개인·외국인·기관을 같은 방법(거래대금 대비 5일 순매수 10분위, t+1 진입)으로
3) 시가총액별: 시장 내 시총 5분위마다 주체별 스프레드
4) 시대별: 동학개미 이전(2010.1~2020.2) / 동학개미(2020.3~2021.12) / 이후(2022~), 주체별
5) 수익률 지속성: 누적 1·5·10·20·60일 + 구간별(1일, 2~5일, 6~20일, 21~60일) 증분
6) 통계적 강건성: NW 시차 20/40/60, 겹치지 않는 20일 간격 표본(20개 시작점) t값, 월별 군집
7) 표본 외: 발견 구간(2010~2017) → 검증 구간(2018~), 최근(2023~), 롤링 3년 부호 일관성
"""
import os
import json
import time
import numpy as np
from common import PANEL, OUT, newey_west, pval_from_t, r

t0 = time.time()
dates = np.load(os.path.join(PANEL, "dates.npy"), allow_pickle=True)
T = len(dates)
years = np.array([int(d[:4]) for d in dates])
months = np.array([d[:7] for d in dates])
ALL = dates >= "2010-01-01"


def F(n):
    return np.load(os.path.join(PANEL, f"feat_{n}.npy"), mmap_mode="r")


def RK(n):
    return np.array(np.load(os.path.join(PANEL, f"rank_{n}.npy"), mmap_mode="r"))


EXC = {}


def exc(h):
    if h not in EXC:
        EXC.clear()
        EXC[h] = np.array(F(f"exc{h}"))
    return EXC[h]


def dmean(V, m):
    c = m.sum(1)
    s = np.where(m, V, 0).sum(1, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0, s / c, np.nan)


def series(mask, h, rows=None):
    e = exc(h)
    rows = ALL if rows is None else rows & ALL
    return dmean(e, mask & np.isfinite(e) & rows[:, None])


def test(y, lag):
    mu, se, n = newey_west(y, lag)
    t = mu / se if se and se > 0 else np.nan
    return {"mean": r(mu), "ci": [r(mu - 1.96 * se), r(mu + 1.96 * se)] if np.isfinite(se) else None,
            "t": r(t, 2), "p": r(pval_from_t(t), 5), "days": int(n)}


RES = {"generated_at": time.strftime("%Y-%m-%d %H:%M")}
INV = {"ind": ("개인", RK("m_amt5")), "frg": ("외국인", RK("f_amt5")), "org": ("기관", RK("o_amt5"))}
sg = np.array(F("size_grp"))
TQ = RK("logturn20")
TQ = np.clip(np.ceil(np.nan_to_num(TQ, nan=0) * 5) - 1, -1, 4).astype(np.int8)
size_q = np.where(sg < 0, -1, sg % 5)
ERAS = {
    "pre": ("동학개미 이전 (2010.1~2020.2)", (dates >= "2010-01-01") & (dates <= "2020-02-29")),
    "covid": ("동학개미 (2020.3~2021.12)", (dates >= "2020-03-01") & (dates <= "2021-12-31")),
    "post": ("이후 (2022~)", dates >= "2022-01-01"),
}

# ---- 1·2·4·5·6: 주체별, 보유기간별
RES["by_investor"] = {}
for h in (1, 5, 10, 20, 60):
    for k, (lab, rk) in INV.items():
        top, bot = rk > 0.9, rk <= 0.1
        mid = (rk > 0.4) & (rk <= 0.6)
        st, sb, sm = series(top, h), series(bot, h), series(mid, h)
        blk = RES["by_investor"].setdefault(k, {"label": lab, "horizons": {}})
        # 회전율 5분위 안에서 상위·중간·하위를 따로 잡아 평균(회전율 맞춤 비교)
        tt_, mm_, bb_ = [], [], []
        for q in range(5):
            cq = TQ == q
            tt_.append(series(top & cq, h)); mm_.append(series(mid & cq, h)); bb_.append(series(bot & cq, h))
        st_m, sm_m, sb_m = np.nanmean(tt_, 0), np.nanmean(mm_, 0), np.nanmean(bb_, 0)
        b = {
            "top10": test(st, h), "bottom10": test(sb, h), "middle": test(sm, h),
            "turnover_matched": {"top10": test(st_m, h), "middle": test(sm_m, h), "bottom10": test(sb_m, h),
                                 "buy_effect": test(st_m - sm_m, h), "sell_effect": test(sm_m - sb_m, h), "spread": test(st_m - sb_m, h)},
            "spread": test(st - sb, h),
            "buy_effect_top_minus_mid": test(st - sm, h),
            "sell_effect_mid_minus_bottom": test(sm - sb, h),
            "deciles": [test(series((rk > i / 10) & (rk <= (i + 1) / 10), h), h)["mean"] for i in range(10)],
        }
        if h == 20:
            sp = st - sb
            # 강건성
            rob = {"nw_lag20": test(sp, 20), "nw_lag40": test(sp, 40), "nw_lag60": test(sp, 60)}
            ok = np.where(ALL & np.isfinite(sp))[0]
            ts = []
            for off in range(20):
                sub = sp[ok[off::20]]
                mu, se, n = newey_west(sub, 1)
                if se:
                    ts.append(mu / se)
            rob["nonoverlap_20d"] = {"t_median": r(float(np.median(ts)), 2), "t_min": r(float(np.min(ts)), 2),
                                     "t_max": r(float(np.max(ts)), 2), "n_per_sample": int(len(ok) // 20),
                                     "note": "20거래일마다 하나씩 뽑아 겹침이 없는 표본 20개(시작점 0~19)의 단순 t값"}
            # 월별 군집: 월 평균 스프레드의 t (월은 20일 보유와 겹치므로 NW 시차 1)
            mm = {}
            for i in ok:
                mm.setdefault(months[i], []).append(sp[i])
            mv = np.array([np.mean(v) for v in mm.values()])
            mu, se, n = newey_west(mv, 1)
            rob["monthly_mean_nw1"] = {"mean": r(mu), "t": r(mu / se, 2), "months": int(n)}
            b["robustness"] = rob
            # 시대별
            b["eras"] = {ek: {"label": el, "spread": test(sp[er], 20), "buy_effect": test((st - sm)[er], 20),
                              "sell_effect": test((sm - sb)[er], 20)} for ek, (el, er) in ERAS.items()}
            # 시총 5분위별
            sz = []
            for q in range(5):
                cm = size_q == q
                a_, b_ = series(top & cm, 20), series(bot & cm, 20)
                m_ = series(mid & cm, 20)
                sz.append({"quintile": q + 1, "spread": test(a_ - b_, 20), "top10": test(a_, 20), "bottom10": test(b_, 20),
                           "buy_effect": test(a_ - m_, 20), "sell_effect": test(m_ - b_, 20)})
            b["by_size"] = sz
            # 표본 외
            b["oos"] = {
                "discovery_2010_2017": test(sp[(dates >= "2010-01-01") & (dates <= "2017-12-31")], 20),
                "holdout_2018_": test(sp[dates >= "2018-01-01"], 20),
                "recent_2023_": test(sp[dates >= "2023-01-01"], 20),
            }
            roll = []
            for y in range(2012, years.max() + 1):
                m = (years >= y - 2) & (years <= y)
                tt = test(sp[m], 20)
                roll.append({"window": f"{y-2}~{y}", "mean": tt["mean"], "t": tt["t"]})
            b["oos"]["rolling_3y"] = roll
            b["oos"]["rolling_3y_same_sign_share"] = r(np.mean([np.sign(x["mean"] or 0) == np.sign(b["spread"]["mean"] or 0) for x in roll]), 3)
            b["by_year"] = {str(y): test(sp[years == y], 20)["mean"] for y in range(2010, years.max() + 1)}
        blk["horizons"][str(h)] = b
    print(f"  h={h} 완료 ({time.time()-t0:.0f}s)", flush=True)

# ---- 5) 구간별 증분: 누적 스프레드 차이로 근사(같은 날 같은 포트폴리오)
inc = {}
for k in INV:
    H = RES["by_investor"][k]["horizons"]
    cum = {h: H[str(h)]["spread"]["mean"] for h in (1, 5, 20, 60)}
    inc[k] = {"d1": cum[1], "d2_5": r(cum[5] - cum[1]), "d6_20": r(cum[20] - cum[5]), "d21_60": r(cum[60] - cum[20]),
              "per_day": {"d1": cum[1], "d2_5": r((cum[5] - cum[1]) / 4), "d6_20": r((cum[20] - cum[5]) / 15), "d21_60": r((cum[60] - cum[20]) / 40)}}
RES["increments"] = {"note": "누적 스프레드(상위10%−하위10%)의 구간 차이 = 그 구간에 더해진 효과(근사). per_day는 하루 평균", **inc}

json.dump(RES, open(os.path.join(OUT, "backtest_extra.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"저장 ({time.time()-t0:.0f}s)")
