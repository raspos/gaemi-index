"""
GAEMI SIGNAL — 연구용 패널 구축 (메모리 절약형: 연도·종목 단위로 날짜×종목 행렬에 직접 채움)

입력
  data/signal_raw/marcap/marcap-YYYY.parquet  (가격·수정 등락률·거래대금·시가총액, 상장폐지 포함)
  data/signal_raw/naver/{code}.parquet         (개인·외국인·기관 순매수 수량, KRX/NXT)
  FinanceDataReader KRX-DESC / KRX-DELISTING   (업종 분류)
출력 (data/signal_raw/panel/)
  wide_{var}.npy (날짜 × 종목 float32), wide_traded.npy(bool), dates.npy, codes.npy, meta.csv,
  coverage.csv, panel_summary.json
"""
import os
import gc
import json
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(BASE, "data", "signal_raw")
OUT = os.path.join(RAW, "panel")
os.makedirs(OUT, exist_ok=True)
START = "2009-11-01"
MCOLS = ["Code", "Date", "Close", "ChangesRatio", "Open", "Volume", "Amount", "Marcap", "Market"]


def sector_map():
    import FinanceDataReader as fdr
    desc = fdr.StockListing("KRX-DESC")[["Code", "Industry"]]
    dl = fdr.StockListing("KRX-DELISTING")[["Symbol", "Industry", "DelistingDate", "Reason"]]
    dl = dl.rename(columns={"Symbol": "Code"})
    dl["DelistingDate"] = pd.to_datetime(dl["DelistingDate"], errors="coerce")
    dl = dl.sort_values("DelistingDate").drop_duplicates("Code", keep="last")
    s = pd.concat([desc.assign(src="KRX-DESC"), dl.assign(src="KRX-DELISTING")], ignore_index=True)
    s = s.drop_duplicates("Code", keep="first")
    s["Industry"] = s["Industry"].fillna("").astype(str).str.strip()
    return s


def main():
    u = pd.read_csv(os.path.join(RAW, "universe_signal.csv"), dtype={"Code": str})
    codes = np.array(sorted(u["Code"].tolist()))
    cidx = pd.Index(codes)
    files = sorted(os.listdir(os.path.join(RAW, "marcap")))

    # 1) 날짜 축
    ds = set()
    for f in files:
        d = pd.read_parquet(os.path.join(RAW, "marcap", f), columns=["Date"])
        ds.update(d["Date"][d["Date"] >= START].dt.strftime("%Y-%m-%d").unique())
    dates = np.array(sorted(ds))
    didx = pd.Index(dates)
    T, N = len(dates), len(codes)
    print(f"패널 {T:,}일 × {N:,}종목", flush=True)

    V = {k: np.full((T, N), np.nan, dtype=np.float32)
         for k in ("ret", "close", "open", "volume", "amount_krx", "mcap", "kospi")}
    # 2) marcap 채우기
    for f in files:
        d = pd.read_parquet(os.path.join(RAW, "marcap", f), columns=MCOLS)
        d = d[(d["Date"] >= START) & d["Market"].isin(["KOSPI", "KOSDAQ"])]
        ci = cidx.get_indexer(d["Code"])
        d = d[ci >= 0]
        ci = ci[ci >= 0]
        di = didx.get_indexer(d["Date"].dt.strftime("%Y-%m-%d"))
        V["ret"][di, ci] = d["ChangesRatio"].values / 100.0
        V["close"][di, ci] = d["Close"].values
        V["open"][di, ci] = d["Open"].values
        V["volume"][di, ci] = d["Volume"].values
        V["amount_krx"][di, ci] = d["Amount"].values
        V["mcap"][di, ci] = d["Marcap"].values
        V["kospi"][di, ci] = (d["Market"].values == "KOSPI").astype(np.float32)
        del d
        gc.collect()
    print("marcap 채움", flush=True)

    # 3) 네이버 수급 채우기 (금액 = 순매수 수량 × 종가; NXT는 NXT 종가)
    F = {k: np.full((T, N), np.nan, dtype=np.float32) for k in ("ind", "frg", "org", "ind_krx", "nxt_amt")}
    cov_rows = []
    close = V["close"]
    for j, c in enumerate(codes):
        p = os.path.join(RAW, "naver", f"{c}.parquet")
        if not os.path.exists(p):
            cov_rows.append((c, 0))
            continue
        d = pd.read_parquet(p)
        if d.empty or "has_krx" not in d:
            cov_rows.append((c, 0))
            continue
        d = d[d["has_krx"].astype(bool)]
        di = didx.get_indexer(d["date"])
        ok = di >= 0
        d, di = d[ok], di[ok]
        px = close[di, j].astype(np.float64)
        nx = d["nxt_close"].fillna(0).values.astype(np.float64)
        npx = np.where(nx > 0, nx, px)
        for k, kc, nc in (("ind", "krx_ind_net", "nxt_ind_net"), ("frg", "krx_frg_net", "nxt_frg_net"), ("org", "krx_org_net", "nxt_org_net")):
            F[k][di, j] = d[kc].values.astype(np.float64) * px + d[nc].fillna(0).values.astype(np.float64) * npx
        F["ind_krx"][di, j] = d["krx_ind_net"].values.astype(np.float64) * px
        F["nxt_amt"][di, j] = d["nxt_vol"].fillna(0).values.astype(np.float64) * npx
        cov_rows.append((c, len(d)))
    print("수급 채움", flush=True)
    # 종가가 없는 날(marcap 미관측)의 수급은 버림
    for k in F:
        F[k][~np.isfinite(close)] = np.nan
    amount = V["amount_krx"] + np.nan_to_num(F["nxt_amt"])
    for k in ("ind", "frg", "org", "ind_krx"):
        np.save(os.path.join(OUT, f"wide_{k}.npy"), F[k])
    np.save(os.path.join(OUT, "wide_amount.npy"), amount.astype(np.float32))
    has_flow = np.isfinite(F["ind"])
    del F, amount
    gc.collect()

    # 4) 수익률 정제
    #  - 거래 없는 날(거래정지 등): 수익률 0, traded=False (그날 진입·청산 불가)
    #  - 가격제한폭(2015-06-15 이전 ±15%, 이후 ±30%) 초과: 신규상장·재상장·거래재개 첫날의 기준가 문제.
    #    직전 체결 종가 대비 원가격 수익률이 제한폭 안이면 그 값, 아니면 결측(그 구간 성과 계산에서 제외)
    traded = np.nan_to_num(V["volume"]) > 0
    listed = np.isfinite(close)
    last_close = pd.DataFrame(np.where(traded, close, np.nan)).ffill().shift(1).values.astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = close / last_close - 1
    del last_close
    lim = np.where(dates < "2015-06-15", 0.155, 0.31)[:, None].astype(np.float32)
    ret = V["ret"]
    over = traded & (np.abs(ret) > lim)
    # 정리매매처럼 가격제한이 없는 날: 수정 등락률과 원가격 수익률이 일치하면 실제 가격 변동이므로 그대로 둔다
    agree = over & np.isfinite(raw) & (np.abs(raw - ret) <= 0.02 + 0.02 * np.abs(ret))
    fixed = over & ~agree & np.isfinite(raw) & (np.abs(raw) <= lim)
    ret[fixed] = raw[fixed]
    missing = over & ~agree & ~fixed
    ret[missing] = np.nan
    ret[listed & ~traded] = 0.0
    # 상장폐지 종목 마지막 10거래일 안의 결측 건수(상장폐지 손실 누락 점검)
    last_i = T - 1 - np.argmax(listed[::-1], axis=0)
    delisted = last_i < T - 1
    near_end = (np.arange(T)[:, None] > (last_i[None, :] - 10)) & delisted[None, :]
    ret_fix = {"over_limit": int(over.sum()), "kept_real_moves": int(agree.sum()), "replaced_with_raw": int(fixed.sum()),
               "set_missing": int(missing.sum()), "set_missing_in_last10_of_delisted": int((missing & near_end).sum()),
               "kept_real_moves_in_last10_of_delisted": int((agree & near_end).sum()),
               "no_trade_days": int((listed & ~traded).sum())}
    del near_end
    split_like = int(np.nansum(traded & (np.abs(raw - ret) > 0.05)))
    del raw, over, fixed, agree, missing
    for k, W in V.items():
        np.save(os.path.join(OUT, f"wide_{k}.npy"), W)
    np.save(os.path.join(OUT, "wide_traded.npy"), traded)
    np.save(os.path.join(OUT, "dates.npy"), dates)
    np.save(os.path.join(OUT, "codes.npy"), codes)

    # 5) 커버리지: 거래일 중 수급 관측 비율
    tdays = traded.sum(0)
    fdays = (traded & has_flow).sum(0)
    cov = pd.DataFrame({"Code": codes, "trade_days": tdays, "flow_days": fdays})
    cov["coverage"] = np.where(tdays > 0, fdays / np.maximum(tdays, 1), np.nan)
    cov.to_csv(os.path.join(OUT, "coverage.csv"), index=False, encoding="utf-8-sig")

    # 6) 메타·업종
    s = sector_map()
    meta = u.merge(s, on="Code", how="left")
    meta["Industry"] = meta["Industry"].fillna("").replace("", "미분류")
    meta = meta.set_index("Code").loc[codes].reset_index()
    meta.to_csv(os.path.join(OUT, "meta.csv"), index=False, encoding="utf-8-sig")

    summary = {
        "dates": [str(dates[0]), str(dates[-1])], "n_dates": int(T), "n_codes": int(N),
        "stock_days_listed": int(listed.sum()), "stock_days_traded": int(traded.sum()),
        "return_cleaning": ret_fix,
        "flow_coverage_overall": float(fdays.sum() / tdays.sum()),
        "codes_coverage_lt_95pct": int((cov["coverage"] < 0.95).sum()),
        "codes_without_flow": int((fdays == 0).sum()),
        "days_adjusted_ret_differs_from_raw_close_ret_gt5pct": split_like,
        "industry_unclassified": int((meta["Industry"] == "미분류").sum()),
    }
    json.dump(summary, open(os.path.join(OUT, "panel_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
