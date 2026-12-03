"""
GAEMI SIGNAL — 장기 수급 원자료 수집기 (2010-01 ~ 현재)

- 유니버스: marcap(FinanceData/marcap) 일별 데이터에 2009-11 이후 한 번이라도 등장한
  코스피·코스닥 일반 보통주 전체 (상장폐지 종목 포함 → 생존편향 차단)
- 수급: 네이버 증권 investor-trend v2 API (KRX·NXT 분리 개인/외국인/기관 순매수 수량)
- 저장: data/signal_raw/naver/{code}.parquet (종목별, 재실행 시 이미 받은 종목은 건너뜀)
- 실패는 조용히 넘기지 않는다: 페이지 실패 시 재시도 후 data/signal_raw/naver_failed.json 에 기록

사용:
  python scripts/signal/collect_history.py --pilot 50     # 시험 수집
  python scripts/signal/collect_history.py                # 전체 수집(재개 가능)
  python scripts/signal/collect_history.py --refresh CODE # 특정 종목 재수집
"""
import os
import sys
import json
import time
import asyncio
import argparse
import aiohttp
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(BASE, "data", "signal_raw")
MARCAP_DIR = os.path.join(RAW, "marcap")
NAVER_DIR = os.path.join(RAW, "naver")
os.makedirs(NAVER_DIR, exist_ok=True)

MIN_DATE = "2009-11-01"   # 2010-01 신호 산출을 위한 워밍업 포함
URL = "https://stock.naver.com/api/stockSecurity/investor-trend/v2/domestic/{code}/paged?exchangeType=all&size=200&index={idx}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def build_universe():
    """marcap 연도 파일에서 일반 보통주 유니버스를 만든다."""
    files = sorted(f for f in os.listdir(MARCAP_DIR) if f.endswith(".parquet"))
    frames = []
    for f in files:
        d = pd.read_parquet(os.path.join(MARCAP_DIR, f), columns=["Code", "Name", "Market", "Dept", "Date"])
        d = d[d["Date"] >= MIN_DATE]
        frames.append(d)
    m = pd.concat(frames, ignore_index=True)
    m = m[m["Market"].isin(["KOSPI", "KOSDAQ"])]
    g = m.sort_values("Date").groupby("Code").agg(
        Name=("Name", "last"), Market=("Market", "last"), Dept=("Dept", "last"),
        first=("Date", "min"), last=("Date", "max"), days=("Date", "count"))
    g = g.reset_index()
    code = g["Code"].astype(str)
    name = g["Name"].astype(str)
    dept = g["Dept"].astype(str)
    is_common = code.str.fullmatch(r"\d{5}0")
    is_spac = name.str.contains("스팩|SPAC|기업인수목적", regex=True)
    is_reit = name.str.contains("리츠|REIT|코크렙|인프라|맥쿼리|유전|선박|해운투자|바다로", regex=True)
    is_foreign = code.str.startswith("9") | dept.str.contains("외국", regex=False)
    keep = is_common & ~is_spac & ~is_reit & ~is_foreign
    g["excluded_reason"] = ""
    g.loc[~is_common, "excluded_reason"] = "non_common"
    g.loc[is_spac, "excluded_reason"] = "spac"
    g.loc[is_reit, "excluded_reason"] = "reit_fund"
    g.loc[is_foreign, "excluded_reason"] = "foreign"
    g.to_csv(os.path.join(RAW, "universe_all_codes.csv"), index=False, encoding="utf-8-sig")
    u = g[keep].copy()
    u.to_csv(os.path.join(RAW, "universe_signal.csv"), index=False, encoding="utf-8-sig")
    return u


def _i(x):
    try:
        return int(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _f(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def parse_item(it):
    k = it.get("krx") or {}
    n = it.get("nxt") or {}
    return {
        "date": it.get("localTradedAt"),
        "frg_hold_qty": _i(it.get("foreignHoldingStockQuantity")),
        "frg_hold_ratio": _f(it.get("foreignHoldingRatio")),
        "has_krx": bool(k),
        "krx_ind_net": _i(k.get("individualNetVolume")),
        "krx_ind_buy": _i(k.get("individualBuyVolume")),
        "krx_ind_sell": _i(k.get("individualSellVolume")),
        "krx_frg_net": _i(k.get("foreignNetVolume")),
        "krx_org_net": _i(k.get("organizationNetVolume")),
        "krx_close": _i(k.get("closingPrice")),
        "krx_reg_close": _i(k.get("regularMarketClosingPrice")),
        "krx_base": _i(k.get("basePrice")),
        "krx_vol": _i(k.get("tradingVolume")),
        "nxt_ind_net": _i(n.get("individualNetVolume")),
        "nxt_frg_net": _i(n.get("foreignNetVolume")),
        "nxt_org_net": _i(n.get("organizationNetVolume")),
        "nxt_close": _i(n.get("closingPrice")),
        "nxt_vol": _i(n.get("tradingVolume")),
    }


async def fetch_code(session, sem, code, min_date=MIN_DATE, max_pages=40):
    rows, total, status = [], None, "ok"
    for idx in range(max_pages):
        data = None
        for attempt in range(5):
            try:
                async with sem:
                    async with session.get(URL.format(code=code, idx=idx), headers=HEADERS,
                                           timeout=aiohttp.ClientTimeout(total=20)) as r:
                        if r.status == 200:
                            data = await r.json(content_type=None)
                            break
                        if r.status in (404, 400):
                            data = {"items": [], "hasNext": False}
                            break
            except Exception:
                pass
            await asyncio.sleep(0.5 * (attempt + 1) ** 2)
        if data is None:
            status = f"page_failed:{idx}"
            break
        if total is None:
            total = _i(data.get("totalCount"))
        items = data.get("items") or []
        rows.extend(parse_item(it) for it in items)
        if not items or not data.get("hasNext"):
            break
        if items[-1].get("localTradedAt", "9999") < min_date:
            break
    return code, rows, total, status


async def run(codes, concurrency=16):
    sem = asyncio.Semaphore(concurrency)
    failed = {}
    done = 0
    t0 = time.time()
    conn = aiohttp.TCPConnector(limit=concurrency * 2, ttl_dns_cache=600)
    async with aiohttp.ClientSession(connector=conn) as s:
        tasks = [fetch_code(s, sem, c) for c in codes]
        for fut in asyncio.as_completed(tasks):
            code, rows, total, status = await fut
            done += 1
            if status != "ok":
                failed[code] = status
            else:
                df = pd.DataFrame(rows)
                if not df.empty:
                    df = df[df["date"] >= MIN_DATE].drop_duplicates("date").sort_values("date")
                df.attrs = {}
                df["code"] = code
                df.to_parquet(os.path.join(NAVER_DIR, f"{code}.parquet"), index=False)
            if done % 100 == 0 or done == len(codes):
                print(f"  {done}/{len(codes)} ({time.time()-t0:.0f}s) 실패 {len(failed)}", flush=True)
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", type=int, default=0)
    ap.add_argument("--refresh", nargs="*", default=None)
    ap.add_argument("--concurrency", type=int, default=16)
    a = ap.parse_args()

    u = build_universe()
    print(f"유니버스: 일반 보통주 {len(u):,}개 (상장 중 {(u['last'] >= u['last'].max()).sum():,})")
    codes = u["Code"].tolist()
    if a.refresh:
        codes = a.refresh
        for c in codes:
            p = os.path.join(NAVER_DIR, f"{c}.parquet")
            if os.path.exists(p):
                os.remove(p)
    elif a.pilot:
        # 상장폐지·소형·대형이 섞이도록 고르게 표본 추출
        codes = u.sort_values("last").iloc[:: max(1, len(u) // a.pilot)]["Code"].tolist()[: a.pilot]
    todo = [c for c in codes if not os.path.exists(os.path.join(NAVER_DIR, f"{c}.parquet"))]
    print(f"수집 대상 {len(todo):,}개 (이미 받은 {len(codes)-len(todo):,}개 건너뜀)")
    failed = asyncio.run(run(todo, a.concurrency))
    fp = os.path.join(RAW, "naver_failed.json")
    prev = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    prev = {k: v for k, v in prev.items() if not os.path.exists(os.path.join(NAVER_DIR, f"{k}.parquet"))}
    prev.update(failed)
    json.dump(prev, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"완료. 실패 {len(failed)}건 → {fp}")
    if failed:
        sys.exit(2)


if __name__ == "__main__":
    main()
