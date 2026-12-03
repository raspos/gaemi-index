"""GAEMI SIGNAL 공통 함수: 패널 로드, 롤링 합, 선행 수익률, Newey–West, BH-FDR, Wilson 구간"""
import os
import math
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(BASE, "data", "signal_raw")
PANEL = os.path.join(RAW, "panel")
OUT = os.path.join(BASE, "data", "signal")
os.makedirs(OUT, exist_ok=True)

HORIZONS = [1, 5, 10, 20, 60]


def load(name, dtype=np.float32):
    return np.load(os.path.join(PANEL, f"wide_{name}.npy")).astype(dtype, copy=False)


def shift(W, k, fill=np.nan):
    """행 방향으로 k만큼 밀기(k>0: 과거 값을 현재로)."""
    out = np.empty_like(W)
    if k > 0:
        out[:k] = fill
        out[k:] = W[:-k]
    elif k < 0:
        out[k:] = fill
        out[:k] = W[-k:]
    else:
        out[:] = W
    return out


def rolling_sum(W, k, min_count=None):
    """최근 k일(오늘 포함) 합. 유효 관측이 min_count(기본 k) 미만이면 NaN."""
    min_count = k if min_count is None else min_count
    X = np.nan_to_num(W.astype(np.float64))
    c = np.cumsum(X, axis=0)
    n = np.cumsum(np.isfinite(W), axis=0, dtype=np.int32)
    s = c - shift(c, k, 0.0)
    m = n - shift(n, k, 0)
    s[m < min_count] = np.nan
    return s.astype(np.float32)


def rolling_mean_std(W, k, min_count):
    X = np.nan_to_num(W.astype(np.float64))
    ok = np.isfinite(W)
    c1 = np.cumsum(X, 0)
    c2 = np.cumsum(X * X, 0)
    n = np.cumsum(ok, 0, dtype=np.int32)
    s1 = c1 - shift(c1, k, 0.0)
    s2 = c2 - shift(c2, k, 0.0)
    m = (n - shift(n, k, 0)).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = s1 / m
        var = (s2 - m * mu * mu) / (m - 1)
        sd = np.sqrt(np.maximum(var, 0))
    mu[m < min_count] = np.nan
    sd[m < min_count] = np.nan
    return mu.astype(np.float32), sd.astype(np.float32)


def forward_returns(ret, listed, horizons=HORIZONS, entry_lag=1):
    """
    신호일 t → 진입 t+entry_lag 종가, 청산 t+entry_lag+h 종가 수익률.
    상장폐지 뒤에는 수익률 0(정리매매 마지막 가격으로 현금화)으로 본다.
    보유 구간 안에 결측 수익률(정제로 지운 날)이 있으면 NaN.
    """
    T, N = ret.shape
    r = ret.astype(np.float64)
    bad = ~np.isfinite(r) & listed
    r0 = np.where(np.isfinite(r), r, 0.0)
    L = np.cumsum(np.log1p(r0), axis=0)
    B = np.cumsum(bad, axis=0, dtype=np.int32)
    out = {}
    for h in horizons:
        a, b = entry_lag, entry_lag + h
        f = np.full((T, N), np.nan, dtype=np.float32)
        if b < T:
            d = L[b:] - L[a:T - h] if a < T else None
            ok = (B[b:] == B[a:T - h])
            v = np.expm1(d)
            v[~ok] = np.nan
            f[: T - b] = v.astype(np.float32)
            # 진입일에 상장돼 있지 않으면 무효
            ent = np.zeros((T, N), dtype=bool)
            ent[: T - a] = listed[a:]
            f[~ent] = np.nan
        out[h] = f
    del L, B, r0
    return out


def newey_west(y, lag):
    """평균과 Newey–West 표준오차."""
    y = np.asarray(y, dtype=np.float64)
    y = y[np.isfinite(y)]
    n = len(y)
    if n < max(30, 3 * lag):
        return np.nan, np.nan, n
    mu = y.mean()
    e = y - mu
    s = e @ e / n
    for l in range(1, lag + 1):
        w = 1 - l / (lag + 1)
        s += 2 * w * (e[l:] @ e[:-l]) / n
    se = math.sqrt(max(s, 0) / n)
    return mu, se, n


def pval_from_t(t):
    from scipy.stats import norm
    return float(2 * (1 - norm.cdf(abs(t)))) if np.isfinite(t) else np.nan


def bh_fdr(pvals, q=0.05):
    p = np.asarray(pvals, dtype=float)
    idx = np.where(np.isfinite(p))[0]
    out = np.full(len(p), np.nan)
    if len(idx) == 0:
        return out
    ps = p[idx]
    order = np.argsort(ps)
    m = len(ps)
    adj = ps[order] * m / (np.arange(m) + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    res = np.empty(m)
    res[order] = np.minimum(adj, 1)
    out[idx] = res
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def rank_pct(W, mask):
    """날짜별(행) 적격 종목 안에서 백분위 순위(0~1]."""
    X = np.where(mask, W, np.nan)
    return pd.DataFrame(X).rank(axis=1, pct=True, method="average").values.astype(np.float32)


def group_mean(values, groups, n_groups):
    """행별로 그룹 평균(그룹 id 0..n_groups-1, -1 은 제외). 반환 T×n_groups."""
    T = values.shape[0]
    out = np.full((T, n_groups), np.nan, dtype=np.float64)
    for g in range(n_groups):
        m = groups == g
        s = np.where(m, values, 0).sum(1, dtype=np.float64)
        c = (m & np.isfinite(values)).sum(1)
        s = np.where(m & np.isfinite(values), values, 0).sum(1, dtype=np.float64)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[:, g] = np.where(c > 0, s / c, np.nan)
    return out


def r(x, nd=4):
    if x is None:
        return None
    try:
        if not np.isfinite(x):
            return None
    except TypeError:
        return x
    return round(float(x), nd)
