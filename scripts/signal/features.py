"""
GAEMI SIGNAL — 신호·통제변수·선행 수익률·벤치마크 산출 (패널 → feat_*.npy)

모든 신호는 신호일 t 장 마감 뒤 알 수 있는 정보만 쓴다. 성과는 t+1 종가 진입.
메모리 절약: 변수를 하나 만들 때마다 저장하고 해제한다.
"""
import os
import gc
import json
import numpy as np
import pandas as pd
import FinanceDataReader as fdr
from common import PANEL, load, shift, rolling_sum, rolling_mean_std, forward_returns, rank_pct, group_mean, HORIZONS


def save(name, W):
    np.save(os.path.join(PANEL, f"feat_{name}.npy"), W.astype(W.dtype if W.dtype == bool or W.dtype.kind == "i" else np.float32, copy=False))


def featp(name):
    return np.load(os.path.join(PANEL, f"feat_{name}.npy"))


def div(a, b):
    with np.errstate(invalid="ignore", divide="ignore"):
        out = a / b
    out[~np.isfinite(out)] = np.nan
    return out.astype(np.float32)


def main():
    dates = np.load(os.path.join(PANEL, "dates.npy"), allow_pickle=True)
    meta = pd.read_csv(os.path.join(PANEL, "meta.csv"), dtype={"Code": str})
    T = len(dates)
    close = load("close")
    listed = np.isfinite(close)
    traded = np.load(os.path.join(PANEL, "wide_traded.npy"))
    N = close.shape[1]

    # ---- 거래대금 롤링, 적격 조건
    amount = load("amount")
    amt5 = rolling_sum(amount, 5)
    amt20 = rolling_sum(amount, 20)
    adv20 = amt20 / 20
    save("logadv20", np.log(np.where(adv20 > 0, adv20, np.nan)))
    mcap = load("mcap")
    mcap = np.where(mcap > 0, mcap, np.nan).astype(np.float32)
    save("logmcap", np.log(mcap))
    # 회전율: 20일 평균 거래대금 ÷ 시가총액
    save("logturn20", np.log(np.where((adv20 > 0) & (mcap > 0), adv20 / mcap, np.nan)))
    age = np.cumsum(listed, axis=0, dtype=np.int32)

    # ---- 개인
    ind = load("ind")
    save("m_abs1", ind)
    save("m_mcap1", div(ind, mcap))
    save("m_amt1", div(ind, amount))
    ind5 = rolling_sum(ind, 5)
    save("m_abs5", ind5)
    save("m_mcap5", div(ind5, mcap))
    m_amt5 = div(ind5, amt5)
    save("m_amt5", m_amt5)
    del ind5
    ind20 = rolling_sum(ind, 20)
    save("m_mcap20", div(ind20, mcap))
    save("m_amt20", div(ind20, amt20))
    del ind20
    # 과거 60일 자기 순매수(시총 대비) 표준화 점수: 오늘 제외 직전 60일
    im = div(ind, mcap)
    mu, sd = rolling_mean_std(shift(im, 1), 60, 40)
    save("m_z60", div(im - mu, sd))
    del mu, sd, im
    # 연속 순매수(+)/순매도(−) 일수
    s = np.sign(np.nan_to_num(ind)).astype(np.int16)
    streak = np.zeros((T, N), dtype=np.int16)
    streak[0] = s[0]
    for t in range(1, T):
        prev, cur = streak[t - 1], s[t]
        same = (np.sign(prev) == cur) & (cur != 0)
        streak[t] = np.where(same, prev + cur, cur)
    streak[~np.isfinite(ind)] = 0
    save("m_streak", streak.astype(np.float32))
    del s, streak, ind
    gc.collect()

    # ---- 외국인·기관
    fo_sum5 = np.zeros_like(m_amt5)
    for k, nm in (("f", "frg"), ("o", "org")):
        x = load(nm)
        save(f"{k}_amt1", div(x, amount))
        x5 = rolling_sum(x, 5)
        a5 = div(x5, amt5)
        save(f"{k}_amt5", a5)
        fo_sum5 = fo_sum5 + a5
        x20 = rolling_sum(x, 20)
        save(f"{k}_amt20", div(x20, amt20))
        del x, x5, x20, a5
        gc.collect()
    save("m_div5", m_amt5 - fo_sum5)
    del fo_sum5, amount, amt20

    # ---- 가격 통제변수
    ret = load("ret")
    logp = np.log1p(np.nan_to_num(ret)).astype(np.float32)
    logp[~listed] = np.nan
    save("ret5", np.expm1(rolling_sum(logp, 5)))
    save("ret20", np.expm1(rolling_sum(logp, 20)))
    del logp
    _, vol20 = rolling_mean_std(ret, 20, 15)
    save("vol20", vol20)
    del vol20
    gc.collect()

    # ---- 적격 조건 (신호일 t) + t+1 진입 가능
    elig = (listed & traded & (close >= 1000) & (adv20 >= 1e8) & (age >= 60) & np.isfinite(m_amt5) & np.isfinite(mcap))
    nxt_traded = np.zeros_like(traded)
    nxt_traded[:-1] = traded[1:]
    elig &= nxt_traded
    np.save(os.path.join(PANEL, "feat_elig.npy"), elig)
    del adv20, age, m_amt5, amt5, nxt_traded, close
    gc.collect()

    # ---- 선행 수익률 (마지막 관측 뒤 = 상장폐지, 수익률 0으로 현금화)
    first = np.argmax(listed, axis=0)
    last = T - 1 - np.argmax(listed[::-1], axis=0)
    ar = np.arange(T)[:, None]
    in_life = (ar >= first[None, :]) & (ar <= last[None, :])
    after = ar > last[None, :]
    ret_f = np.where(in_life, ret, np.nan).astype(np.float32)
    ret_f[after] = 0.0
    life = in_life | after
    del ret, in_life, after
    fw0 = forward_returns(ret_f, life, [20], entry_lag=0)[20]
    fw0[~elig] = np.nan
    save("fwd0_20", fw0)
    del fw0
    for h in HORIZONS:
        f = forward_returns(ret_f, life, [h], entry_lag=1)[h]
        f[~elig] = np.nan
        save(f"fwd{h}", f)
        del f
        gc.collect()
    # 상장폐지 최악 가정 민감도: 비자발적 상장폐지(합병·이전·지주회사 전환 등 제외) 종목 중
    # 마지막 10 상장일에 거래가 없던(정리매매 가격이 잡히지 않은) 종목은 마지막 날 가치 0(−100%)으로 처리
    reason = meta.get("Reason", pd.Series([""] * N)).fillna("").astype(str).values
    voluntary = pd.Series(reason).str.contains("합병|이전|지주|자진|공개매수|완전자회사|주식교환|포괄", regex=True).values
    delisted = last < T - 1
    no_trade_end = np.array([not traded[max(0, last[j] - 9):last[j] + 1, j].any() if delisted[j] else False for j in range(N)])
    worst = delisted & ~voluntary & no_trade_end
    ret_dl = ret_f.copy()
    ret_dl[last[worst], np.where(worst)[0]] = -0.9999
    f = forward_returns(ret_dl, life, [20], entry_lag=1)[20]
    f[~elig] = np.nan
    save("fwd20_dlworst", f)
    json.dump({"involuntary_delisted": int((delisted & ~voluntary).sum()), "voluntary_delisted": int((delisted & voluntary).sum()),
               "worst_case_codes_no_trade_last10": int(worst.sum())},
              open(os.path.join(PANEL, "delisting_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    del ret_dl, f
    del ret_f, life
    gc.collect()

    # ---- 시장지수
    idx = {}
    for sym, nm in (("KS11", "kospi"), ("KQ11", "kosdaq")):
        s_ = fdr.DataReader(sym, "2009-10-01")["Close"]
        s_.index = s_.index.strftime("%Y-%m-%d")
        idx[nm] = s_.reindex(dates).ffill().values.astype(np.float64)
    pd.DataFrame({"date": dates, "kospi": idx["kospi"], "kosdaq": idx["kosdaq"]}).to_csv(
        os.path.join(PANEL, "index_levels.csv"), index=False)

    # ---- 시장 × 시총 5분위 그룹
    is_k = load("kospi") > 0.5
    size_grp = np.full((T, N), -1, dtype=np.int8)
    for mk, mm in ((0, is_k), (1, ~is_k)):
        pr = rank_pct(mcap, elig & mm)
        q = np.nan_to_num(np.ceil(pr * 5), nan=0).astype(np.int8)
        size_grp = np.where(q > 0, (mk * 5 + q - 1).astype(np.int8), size_grp)
        del pr, q
    np.save(os.path.join(PANEL, "feat_size_grp.npy"), size_grp)
    del mcap
    inds = meta["Industry"].fillna("미분류").values
    uniq = {v: i for i, v in enumerate(sorted(set(inds)))}
    ind_id = np.array([uniq[v] for v in inds], dtype=np.int32)
    ng = len(uniq)

    for h in HORIZONS:
        f = featp(f"fwd{h}")
        gm = group_mean(f, size_grp, 10)
        bench = np.take_along_axis(gm, np.clip(size_grp, 0, 9).astype(np.int64), axis=1).astype(np.float32)
        exc = f - bench
        exc[size_grp < 0] = np.nan
        save(f"exc{h}", exc)
        del gm, bench, exc
        ix = np.full((T, N), np.nan, dtype=np.float32)
        for nm, mm in (("kospi", is_k), ("kosdaq", ~is_k)):
            lv = idx[nm]
            fr = np.full(T, np.nan)
            if 1 + h < T:
                fr[: T - 1 - h] = lv[1 + h:] / lv[1:T - h] - 1
            ix = np.where(mm, fr[:, None].astype(np.float32), ix)
        save(f"exi{h}", f - ix)
        del ix
        # 업종 대비: 같은 날 같은 업종 적격 종목 평균(자기 제외), 6종목 이상 업종만
        ok = np.isfinite(f)
        f0 = np.where(ok, f, 0).astype(np.float64)
        S = np.zeros((T, ng)); C = np.zeros((T, ng), dtype=np.int32)
        for gi in range(ng):
            cols = ind_id == gi
            S[:, gi] = f0[:, cols].sum(1)
            C[:, gi] = ok[:, cols].sum(1)
        Ssel = S[:, ind_id]
        Csel = C[:, ind_id]
        with np.errstate(invalid="ignore", divide="ignore"):
            loo = (Ssel - f0) / (Csel - 1)
        exs = (f - loo).astype(np.float32)
        exs[(Csel < 6) | ~ok] = np.nan
        save(f"exs{h}", exs)
        del S, C, Ssel, Csel, loo, exs, f, f0, ok
        gc.collect()
        print(f"  선행 수익률·벤치마크 h={h} 완료", flush=True)

    summ = {
        "eligible_stock_days": int(elig.sum()),
        "eligible_per_day_median": int(np.median(elig.sum(1)[60:])),
        "first_signal_date": str(dates[np.argmax(elig.sum(1) > 0)]),
    }
    json.dump(summ, open(os.path.join(PANEL, "features_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(summ)


if __name__ == "__main__":
    main()
