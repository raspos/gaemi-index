"""
GAEMI SIGNAL — 매일 갱신 (GitHub Actions에서 기존 원장 갱신 직후 실행)

입력
  data/ledger_shards/*.parquet        기존 GAEMI INDEX 영속 원장 (KRX/NXT 개인 순매수, 외국인·기관 KRX)
  data/signal/signal_table.json       장기 백테스트(2010~)로 만든 유사 사례 조회표
  data/signal/market_gauge_history.csv 시장 게이지 과거 값(2010~)
  FinanceDataReader 공개 KRX 캐시 원장 기준일 시가총액·시장 구분 (실패 시 universe.parquet)
출력
  docs/data/signal_today.json / .js   오늘의 GAEMI SIGNAL 화면 데이터
  data/signal/market_gauge_history.csv (오늘 값 추가)
  data/signal/signal_daily_audit.json  점검 결과

주의: 원장에는 외국인·기관 NXT 수급이 없어 오늘 화면의 외국인·기관 강도는 KRX 기준이다(연구 패널은 KRX+NXT).
거래대금은 수량×종가 추정(연구 패널은 KRX 실제 거래대금+NXT 추정).
"""
import os
import sys
import json
import math
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
BASE = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(BASE, "data")
SIG = os.path.join(DATA, "signal")
DOCS = os.path.join(BASE, "docs", "data")
from ledger_loader import load_raw_ledger  # noqa: E402
from collect_data import read_market_cap_snapshot  # noqa: E402

NC = 54


def r(x, nd=4):
    try:
        return None if x is None or not np.isfinite(x) else round(float(x), nd)
    except TypeError:
        return None


def load_panel(days=150):
    cols = ["code", "date", "base_price", "reg_close", "krx_vol", "krx_ind_net_vol", "krx_frg_net_vol",
            "krx_org_net_vol", "nxt_ind_net_vol", "nxt_close", "nxt_vol"]
    d = load_raw_ledger(needed_cols=cols, verify_integrity=True)
    all_dates = sorted(d["date"].unique())
    keep = set(all_dates[-days:])
    d = d[d["date"].isin(keep)].copy()
    px = d["reg_close"].astype(float)
    npx = np.where(d["nxt_close"] > 0, d["nxt_close"], d["reg_close"]).astype(float)
    d["ind"] = d["krx_ind_net_vol"] * px + d["nxt_ind_net_vol"] * npx
    d["frg"] = d["krx_frg_net_vol"] * px
    d["org"] = d["krx_org_net_vol"] * px
    d["amount"] = d["krx_vol"] * px + d["nxt_vol"] * npx
    d["ret"] = np.where(d["base_price"] > 0, d["reg_close"] / d["base_price"] - 1, np.nan)
    lim = 0.31
    d.loc[d["ret"].abs() > lim, "ret"] = np.nan
    d.loc[d["krx_vol"] <= 0, "ret"] = 0.0
    W = {k: d.pivot(index="date", columns="code", values=k).sort_index() for k in
         ("ind", "frg", "org", "amount", "ret", "reg_close", "krx_vol")}
    return W


def market_caps(codes, close_today, as_of):
    def _fill(df, src):
        if "MarketId" in df.columns:
            df["Market"] = df["MarketId"].map({"STK": "KOSPI", "KSQ": "KOSDAQ"}).fillna(df["Market"])
        df["Market"] = df["Market"].replace({"KOSDAQ GLOBAL": "KOSDAQ"})
        df["Marcap"] = pd.to_numeric(df.get("Marcap"), errors="coerce")
        stocks = pd.to_numeric(df.get("Stocks"), errors="coerce")
        need = df["Marcap"].isna() | (df["Marcap"] <= 0)
        if need.any():
            px = pd.to_numeric(close_today.reindex(df.index), errors="coerce")
            calc = np.where((stocks > 0) & (px > 0), stocks * px, np.nan)
            df.loc[need, "Marcap"] = calc[need]
            src = f"{src} (Stocks×종가)"
        cols = [c for c in ("Name", "Market", "Marcap", "Dept") if c in df.columns]
        return df[cols], src

    try:
        L = read_market_cap_snapshot(as_of)
        L = L[L["Code"].isin(codes)].drop_duplicates("Code").set_index("Code")
        if L.empty:
            raise ValueError("KRX cache snapshot matched 0 codes")
        return _fill(L, f"FinanceDataReader KRX snapshot ({as_of})")
    except Exception as e:  # 네트워크 실패 시 저장된 유니버스
        u = pd.read_parquet(os.path.join(DATA, "universe.parquet"))
        u = u[u["Code"].isin(codes)].rename(columns={"MarketName": "Market"}).drop_duplicates("Code").set_index("Code")
        return _fill(u, f"universe.parquet (KRX 캐시 실패, 저장 자료 사용: {e})")


def main():
    table = json.load(open(os.path.join(SIG, "signal_table.json"), encoding="utf-8"))
    measure = table["measure"]
    W = load_panel()
    dates = W["ind"].index.tolist()
    today = dates[-1]
    codes = W["ind"].columns
    mc, mc_src = market_caps(list(codes), W["reg_close"].loc[today], today)
    names = mc["Name"].reindex(codes)
    market = mc["Market"].reindex(codes)
    mcap = pd.to_numeric(mc["Marcap"].reindex(codes), errors="coerce").astype(float)

    roll = lambda k, n: W[k].rolling(n, min_periods=n).sum()
    amt5, amt20 = roll("amount", 5), roll("amount", 20)
    im = W["ind"].div(mcap, axis=1)
    im_prev = im.shift(1)
    im_mu = im_prev.rolling(60, min_periods=40).mean()
    im_sd = im_prev.rolling(60, min_periods=40).std(ddof=1).replace(0, np.nan)
    s_sign = np.sign(np.nan_to_num(W["ind"].values)).astype(np.int16)
    streak_arr = np.zeros_like(s_sign, dtype=np.int16)
    if len(s_sign) > 0:
        streak_arr[0] = s_sign[0]
        for ti in range(1, len(s_sign)):
            prev_s, cur_s = streak_arr[ti - 1], s_sign[ti]
            same_s = (np.sign(prev_s) == cur_s) & (cur_s != 0)
            streak_arr[ti] = np.where(same_s, prev_s + cur_s, cur_s)
    streak_df = pd.DataFrame(streak_arr.astype(float), index=W["ind"].index, columns=W["ind"].columns)
    streak_df[~W["ind"].notna()] = np.nan
    feats = {
        "m_amt5": roll("ind", 5) / amt5,
        "m_amt20": roll("ind", 20) / amt20,
        "m_amt1": W["ind"] / W["amount"],
        "m_mcap5": roll("ind", 5).div(mcap, axis=1),
        "m_mcap20": roll("ind", 20).div(mcap, axis=1),
        "m_mcap1": W["ind"].div(mcap, axis=1),
        "m_abs1": W["ind"], "m_abs5": roll("ind", 5),
        "m_z60": (im - im_mu) / im_sd,
        "m_streak": streak_df,
        "m_div5": (roll("ind", 5) / amt5) - (roll("frg", 5) / amt5 + roll("org", 5) / amt5),
        "f_amt5": roll("frg", 5) / amt5, "o_amt5": roll("org", 5) / amt5,
        "f_amt1": W["frg"] / W["amount"], "o_amt1": W["org"] / W["amount"],
    }
    if measure not in feats:
        raise SystemExit(f"일별 산출이 지원하지 않는 강도 산식: {measure}")
    logp = np.log1p(W["ret"].fillna(0))
    ret5 = np.expm1(logp.rolling(5).sum())
    ret20 = np.expm1(logp.rolling(20).sum())
    age = W["reg_close"].notna().cumsum()

    t = today
    adv20 = amt20.loc[t] / 20
    code_s = pd.Series(codes.astype(str), index=codes)
    name_s = names.fillna("").astype(str)
    dept_s = mc["Dept"].reindex(codes).fillna("").astype(str) if "Dept" in mc else pd.Series("", index=codes)
    is_univ = (
        code_s.str.fullmatch(r"\d{5}0")
        & ~name_s.str.contains("스팩|SPAC|기업인수목적", regex=True)
        & ~name_s.str.contains("리츠|REIT|코크렙|인프라|맥쿼리|유전|선박|해운투자|바다로", regex=True)
        & ~code_s.str.startswith("9")
        & ~dept_s.str.contains("외국", regex=False)
    )
    elig = ((W["reg_close"].loc[t] >= 1000) & (adv20 >= 1e8) & (W["krx_vol"].loc[t] > 0) & (age.loc[t] >= 60)
            & feats[measure].loc[t].notna() & mcap.notna() & (mcap > 0) & market.isin(["KOSPI", "KOSDAQ"]) & is_univ)
    E = elig[elig].index
    rk = feats[measure].loc[t, E].rank(pct=True)
    dec = np.clip(np.ceil(rk * 10) - 1, 0, 9).astype(int)
    r20k = ret20.loc[t, E].rank(pct=True)
    ret_t = np.clip(np.ceil(r20k * 3) - 1, 0, 2).astype(int)
    size_t = pd.Series(0, index=E)
    mkt = (market[E] == "KOSDAQ").astype(int)
    for m in (0, 1):
        ix = mkt[mkt == m].index
        q = np.ceil(mcap[ix].rank(pct=True) * 5)
        size_t[ix] = np.where(q <= 2, 0, np.where(q == 3, 1, 2))
    turn = (adv20[E] / mcap[E]).rank(pct=True)
    turn_t = np.clip(np.ceil(turn * 3) - 1, 0, 2).astype(int)
    cell = dec * NC + ret_t * 18 + turn_t * 6 + size_t * 2 + mkt
    skill = table["rules"]["oos_skill_under"]
    min_n = table["rules"]["min_n"]

    def verdict(c, h):
        x = table["horizons"][str(h)][int(c)]
        if x["n"] < min_n:
            return "판단 유보", x
        if (skill.get(str(h)) or 0) <= 0:
            return "신호 없음", x
        q = x.get("q_diff")
        if q is None or q >= 0.05 or x.get("under_minus_ctrl") is None:
            return "신호 없음", x
        return ("하락 위험" if x["under_minus_ctrl"] > 0 else "상대 우위"), x

    rows = []
    for code in E:
        c = int(cell[code])
        item = {"code": code, "name": names.get(code), "market": market.get(code),
                "intensity": r(feats[measure].loc[t, code], 4), "rank_pct": r(rk[code], 4), "decile": int(dec[code]) + 1,
                "ret5": r(ret5.loc[t, code]), "ret20": r(ret20.loc[t, code]), "mcap": r(mcap[code], 0),
                "amount5": r(amt5.loc[t, code], 0), "ind5": r(roll("ind", 5).loc[t, code], 0) if False else None,
                "frg5": r(feats["f_amt5"].loc[t, code]), "org5": r(feats["o_amt5"].loc[t, code]),
                "ind1": r(feats["m_amt1"].loc[t, code]), "frg1": r(feats["f_amt1"].loc[t, code]), "org1": r(feats["o_amt1"].loc[t, code]),
                "cell": c, "signal": {}}
        for h in (5, 20, 60):
            v, x = verdict(c, h)
            item["signal"][str(h)] = {"verdict": v, "n": x["n"], "p_down": x["p_down"], "p_down_ci": x["p_down_ci"],
                                      "p_under": x["p_under"], "p_under_ci": x["p_under_ci"], "p_under_ctrl": x["p_under_ctrl"],
                                      "mean_exc": x["mean_exc"], "mean_exc_ci": x["mean_exc_ci"], "q": x.get("q_diff"),
                                      "diff": x.get("under_minus_ctrl"), "n_since_2010": x.get("n_since_2010")}
        item["score"] = r(100 * item["signal"]["20"]["p_under"], 1)
        rows.append(item)
    df = pd.DataFrame(rows)
    ind5 = roll("ind", 5).loc[t]
    df["ind5_won"] = df["code"].map(ind5).round(0)

    top_buy = df.sort_values("intensity", ascending=False).head(20)
    top_sell = df.sort_values("intensity").head(10)
    top_abs = df.sort_values("ind5_won", ascending=False).head(10)
    # 수급 대결: 오늘(1일) 개인과 외국인/기관이 가장 크게 엇갈린 종목
    df["war_if"] = np.minimum(df["ind1"], -df["frg1"])
    df["war_fi"] = np.minimum(df["frg1"], -df["ind1"])
    df["war_io"] = np.minimum(df["ind1"], -df["org1"])
    war = {
        "ind_buy_frg_sell": df.sort_values("war_if", ascending=False).head(8),
        "frg_buy_ind_sell": df.sort_values("war_fi", ascending=False).head(8),
        "ind_buy_org_sell": df.sort_values("war_io", ascending=False).head(8),
    }
    # TRAP 버블: 추정 매매 유형
    def trap_type(x):
        if x["rank_pct"] > 0.8 and x["ret5"] is not None:
            if x["ret5"] >= 0.05: return "chase"
            if x["ret5"] <= -0.05: return "dip"
        if x["rank_pct"] <= 0.2 and x["ret5"] is not None:
            if x["ret5"] >= 0.05: return "profit"
            if x["ret5"] <= -0.05: return "stoploss"
        return None
    df["trap"] = df.apply(trap_type, axis=1)
    bubbles = df[df["trap"].notna()].sort_values("amount5", ascending=False).head(160)

    # 주목할 신호: 표본 충분 + 20일 판정이 신호이고, 칸−통제 차이가 가장 큰 종목
    def strength(x):
        s = x["signal"]["20"]
        return abs((s["p_under"] or 0) - (s["p_under_ctrl"] or 0)) if s["verdict"] in ("하락 위험", "상대 우위") else -1
    df["strength"] = df.apply(strength, axis=1)
    notable = df[df["strength"] > 0].sort_values(["strength", "amount5"], ascending=False).head(5)

    # 시장 게이지: 오늘 값 추가 → 직전 3년 백분위
    gh_path = os.path.join(SIG, "market_gauge_history.csv")
    gh = pd.read_csv(gh_path)
    ag = (W["ind"][E].sum(axis=1).rolling(5).sum() / W["amount"][E].sum(axis=1).rolling(5).sum())
    # 주의: 오늘 적격 종목 집합으로 과거 5일을 합산(근사). 원장 기반 값으로 새 날짜만 덧붙인다.
    new_rows = []
    for d_ in dates[-5:]:
        if d_ not in set(gh["date"]):
            new_rows.append({"date": d_, "intensity5": ag.loc[d_]})
    if new_rows:
        gh = pd.concat([gh, pd.DataFrame(new_rows)], ignore_index=True)
    vals = gh["intensity5"].values
    sc = gh["score"].values.astype(float) if "score" in gh else np.full(len(gh), np.nan)
    for i in range(len(gh)):
        if not np.isfinite(sc[i]) and i >= 250:
            w = vals[max(0, i - 749):i]
            sc[i] = (w < vals[i]).mean() * 100
    gh["score"] = sc
    gh.to_csv(gh_path, index=False)
    gauge_eval = json.load(open(os.path.join(SIG, "model_eval.json"), encoding="utf-8"))["market_gauge"]

    # 최근 성적: 결과가 확정된 최근 60개 신호일, 주체별 강도 상위 10% 종목의 20일 수익률 − 적격 평균
    P = (1 + W["ret"].fillna(0)).cumprod()
    perf = {}
    h = 20
    sig_days = dates[-(60 + h + 1):-(h + 1)]
    for key, f in (("ind", feats["m_amt5"]), ("frg", feats["f_amt5"]), ("org", feats["o_amt5"])):
        ex = []
        for s in sig_days:
            i = dates.index(s)
            e_ = (W["reg_close"].loc[s] >= 1000) & (W["krx_vol"].loc[s] > 0) & f.loc[s].notna()
            ee = e_[e_].index
            fw = P.iloc[i + 1 + h][ee] / P.iloc[i + 1][ee] - 1
            rr = f.loc[s, ee].rank(pct=True)
            topc = rr[rr > 0.9].index
            ex.append(fw[topc].mean() - fw.mean())
        ex = np.array(ex)
        perf[key] = {"mean_exc20": r(np.nanmean(ex)), "win_days": r(np.nanmean(ex > 0)), "days": int(np.isfinite(ex).sum())}
    perf["window"] = [sig_days[0], sig_days[-1]]

    def pack(frame, extra=()):
        cols = ["code", "name", "market", "intensity", "decile", "ret5", "ret20", "mcap", "amount5", "ind5_won", "frg5", "org5", "ind1", "frg1", "org1", "score", "signal", "trap"] + list(extra)
        return [{k: (v if not isinstance(v, float) or np.isfinite(v) else None) for k, v in row.items() if k in cols}
                for row in frame.to_dict("records")]

    out = {
        "as_of": today, "measure": measure, "eligible": int(len(E)), "market_cap_source": mc_src,
        "table_data_through": table.get("data_through_signal"),
        "gauge": {"date": str(gh["date"].iloc[-1]), "score": r(gh["score"].iloc[-1], 1), "intensity5": r(gh["intensity5"].iloc[-1], 5),
                  "history": gh.tail(500)[["date", "score"]].round(1).values.tolist(),
                  "tests": {k: gauge_eval["tests"].get(k) for k in ("kospi_20", "kosdaq_20", "equal_weight_20")}},
        "top_buy": pack(top_buy), "top_sell": pack(top_sell), "top_abs": pack(top_abs),
        "war": {k: pack(v) for k, v in war.items()},
        "bubbles": pack(bubbles), "notable": pack(notable),
        "recent_perf": perf,
        "verdict_counts": df["signal"].map(lambda s: s["20"]["verdict"]).value_counts().to_dict(),
    }
    os.makedirs(DOCS, exist_ok=True)
    js = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(DOCS, "signal_today.json"), "w", encoding="utf-8").write(js)
    open(os.path.join(DOCS, "signal_today.js"), "w", encoding="utf-8").write("window.SIGNAL_TODAY=" + js + ";")
    audit = {"as_of": today, "eligible": int(len(E)), "market_cap_source": mc_src,
             "missing_mcap": int(mcap.isna().sum()), "top_buy_n": len(top_buy), "verdicts": out["verdict_counts"]}
    json.dump(audit, open(os.path.join(SIG, "signal_daily_audit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == "__main__":
    main()
