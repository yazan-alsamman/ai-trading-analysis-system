"""Model on the pools, step 2: features (plan MODEL_POOLS_PLAN.md section 4).
Every value is known at the close of the decision minute m. Directional values are multiplied by the trade's side
(positive = in the trade's favor); the side itself is NOT a feature.
Run as a module to build datasets/model_pools/features.parquet and run the leakage tests."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .range_build import day_vwap
from .zones_build import wilder_atr_h1
from .mp_data import OUT

CAT = ["family", "pool"]


def _ema_slope_tf(close: pd.Series, tf: str, idx: pd.DatetimeIndex) -> np.ndarray:
    x = close.resample(tf).last().dropna()
    e = x.ewm(span=50, adjust=False).mean()
    sl = e - e.shift(3)
    sl.index = sl.index + pd.Timedelta(tf)          # known once the bar is complete
    return sl.reindex(idx, method="ffill").to_numpy()


def market_context(b: pd.DataFrame) -> dict[str, np.ndarray]:
    c = b["close"]
    td = b["tday"].to_numpy()
    g = b.groupby("tday")
    day = g.agg(op=("open", "first"), hi=("high", "max"), lo=("low", "min"), cl=("close", "last"))
    dmap = lambda s: s.reindex(td).to_numpy()                                   # noqa: E731
    d_ema = day["cl"].ewm(span=50, adjust=False).mean()
    d_slope = (d_ema - d_ema.shift(3)).shift(1)                                  # completed days only
    rng = day["hi"] - day["lo"]
    med20 = rng.rolling(20, min_periods=10).median().shift(1)
    atr = b["atr"]
    atr_day = atr.groupby(td).median()
    atr_med20 = pd.Series(atr_day.to_numpy(), index=atr_day.index).rolling(20, min_periods=10).median().shift(1)
    lr = np.log(c).diff()
    return {
        "close": c.to_numpy(), "atr": atr.to_numpy(), "hour": b["ny_mod"].to_numpy() // 60,
        "dow": b["tdow"].to_numpy() if "tdow" in b else b.index.dayofweek.to_numpy(),
        "dhi": g["high"].cummax().to_numpy(), "dlo": g["low"].cummin().to_numpy(), "dop": dmap(day["op"]),
        "pdh": dmap(day["hi"].shift(1)), "pdl": dmap(day["lo"].shift(1)), "vwap": day_vwap(b),
        "med20": dmap(med20), "atr_med20": dmap(atr_med20),
        "s_h1": _ema_slope_tf(c, "1h", b.index), "s_h4": _ema_slope_tf(c, "4h", b.index), "s_d1": dmap(d_slope),
        "vol1h": lr.rolling(60, min_periods=30).std().to_numpy(),
        "vol1d": lr.rolling(1440, min_periods=600).std().to_numpy(),
    }


def market_features(ctx: dict, m: np.ndarray, side: np.ndarray) -> pd.DataFrame:
    c, a = ctx["close"][m], ctx["atr"][m]
    s = side.astype(float)
    cl = ctx["close"]

    def back(k):
        mk = np.clip(m - k, 0, None)
        return s * (c - cl[mk]) / a
    up50, dn50 = np.ceil(c / 50) * 50, np.floor(c / 50) * 50
    ahead = lambda hi, lo: np.where(s > 0, hi - c, c - lo) / a                  # noqa: E731
    behind = lambda hi, lo: np.where(s > 0, c - lo, hi - c) / a                 # noqa: E731
    return pd.DataFrame({
        "hour": ctx["hour"][m], "dow": ctx["dow"][m],
        "room_atr": np.maximum(ctx["med20"][m] - (ctx["dhi"][m] - ctx["dlo"][m]), 0) / a,
        "day_ahead": ahead(ctx["dhi"][m], ctx["dlo"][m]), "day_behind": behind(ctx["dhi"][m], ctx["dlo"][m]),
        "pd_ahead": ahead(ctx["pdh"][m], ctx["pdl"][m]), "pd_behind": behind(ctx["pdh"][m], ctx["pdl"][m]),
        "r50_ahead": ahead(up50, dn50), "r50_behind": behind(up50, dn50),
        "vwap_signed": s * (c - ctx["vwap"][m]) / a,
        "slope_h1": s * ctx["s_h1"][m] / a, "slope_h4": s * ctx["s_h4"][m] / a, "slope_d1": s * ctx["s_d1"][m] / a,
        "ret15": back(15), "ret60": back(60), "ret240": back(240), "ret_day": s * (c - ctx["dop"][m]) / a,
        "atr_rel": a / ctx["atr_med20"][m],
        "range_rel": (ctx["dhi"][m] - ctx["dlo"][m]) / ctx["med20"][m],
        "vol_ratio": ctx["vol1h"][m] / ctx["vol1d"][m],
    })


def crowding(t_ns: np.ndarray, cand: pd.DataFrame) -> pd.DataFrame:
    """Candidates in the 30 minutes before (not including) the decision minute, same / opposite side; distinct
    families on the same side in the 60 minutes before."""
    from collections import Counter
    tm = t_ns[cand["m"].to_numpy()]
    sd = cand["side"].to_numpy()
    fam = cand["family"].to_numpy()
    out = {k: np.zeros(len(cand)) for k in ("crowd_same30", "crowd_opp30", "fams_same60")}
    for s in (1, -1):
        mine = sd == s
        q = tm[mine]
        same_ts, other_ts = np.sort(tm[mine]), np.sort(tm[~mine])
        out["crowd_same30"][mine] = np.searchsorted(same_ts, q, "left") - np.searchsorted(same_ts, q - 30 * 60e9, "left")
        out["crowd_opp30"][mine] = np.searchsorted(other_ts, q, "left") - np.searchsorted(other_ts, q - 30 * 60e9, "left")
        idx = np.flatnonzero(mine)
        idx = idx[np.argsort(tm[idx], kind="stable")]
        lo, hi, cnt = 0, 0, Counter()
        for i in idx:
            while hi < len(idx) and tm[idx[hi]] < tm[i]:          # add everything strictly before this minute
                cnt[fam[idx[hi]]] += 1
                hi += 1
            while lo < hi and tm[idx[lo]] < tm[i] - 60 * 60e9:   # drop what is older than 60 minutes
                cnt[fam[idx[lo]]] -= 1
                if cnt[fam[idx[lo]]] == 0:
                    del cnt[fam[idx[lo]]]
                lo += 1
            out["fams_same60"][i] = len(cnt)
    return pd.DataFrame(out)


def recent_perf(cand: pd.DataFrame, key: str, n: int) -> np.ndarray:
    """Mean R of the last n trades of the same `key` group CLOSED at or before the decision minute (exit index <= m)."""
    res = np.full(len(cand), np.nan)
    for _, g in cand.groupby(key):
        order = np.argsort(g["xi"].to_numpy(), kind="stable")
        xs = g["xi"].to_numpy()[order]
        rs = g["r"].to_numpy()[order]
        cs = np.r_[0.0, np.cumsum(rs)]
        k = np.searchsorted(xs, g["m"].to_numpy(), "right")
        k0 = np.maximum(k - n, 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (cs[k] - cs[k0]) / (k - k0)
        v[k - k0 < 5] = np.nan
        res[g.index.to_numpy()] = v
    return res


def build(b: pd.DataFrame | None = None, cand: pd.DataFrame | None = None) -> pd.DataFrame:
    b = load() if b is None else b
    cand = pd.read_parquet(OUT / "cands.parquet") if cand is None else cand
    m, sd = cand["m"].to_numpy(), cand["side"].to_numpy()
    X = market_features(market_context(b), m, sd)
    X["risk_atr"] = cand["risk"].to_numpy() / b["atr"].to_numpy()[m]
    X["cost_risk"] = cand["cost"].to_numpy() / cand["risk"].to_numpy()
    X["tgt_risk"] = cand["tdist"].to_numpy() / cand["risk"].to_numpy()
    X["n_agree"] = cand["n_agree"].to_numpy()
    X = pd.concat([X, crowding(b.index.as_unit("ns").asi8, cand)], axis=1)
    X["fam_recent20"] = recent_perf(cand, "family", 20)
    X["pool_recent50"] = recent_perf(cand, "pool", 50)
    for k in CAT:
        X[k] = cand[k].astype("category").to_numpy()
    return X


def leakage_test(cut: str = "2025-03-14 12:00") -> None:
    """Features of candidates before the cut must not change when every bar after the cut is removed."""
    b = load()
    cand = pd.read_parquet(OUT / "cands.parquet")
    k = b.index.searchsorted(pd.Timestamp(cut, tz="UTC"))
    bc = b.iloc[:k].copy()
    bc["atr"] = wilder_atr_h1(bc).reindex(bc.index, method="ffill").to_numpy()
    sel = cand[(cand["m"] < k - 1) & (cand["m"] > k - 1440 * 30)]
    mk = sel["m"].to_numpy()
    a = market_features(market_context(b), mk, sel["side"].to_numpy())
    c = market_features(market_context(bc), mk, sel["side"].to_numpy())
    diff = (a - c).abs().max()
    bad = diff[diff > 1e-9]
    print("cut test: candidates checked", len(sel), "| features changed:", dict(bad.round(6)) if len(bad) else "none")
    assert not len(bad), "LEAK"
    # recent performance: brute force on a sample must equal the fast version (trades with exit index <= m only)
    v = recent_perf(cand, "family", 20)
    rnd = np.random.default_rng(0)
    worst = 0.0
    for i in rnd.choice(len(cand), 300, replace=False):
        g = cand[(cand["family"] == cand.at[i, "family"]) & (cand["xi"] <= cand.at[i, "m"])].sort_values("xi", kind="stable")
        ref = g["r"].tail(20).mean() if len(g.tail(20)) >= 5 else np.nan
        if np.isfinite(ref) or np.isfinite(v[i]):
            worst = max(worst, abs(ref - v[i]))
    print("recent-perf brute-force check, max difference:", worst)
    assert worst < 1e-9, "recent_perf mismatch"

if __name__ == "__main__":
    X = build()
    X.to_parquet(OUT / "features.parquet")
    print(X.shape)
    print(X.describe().T[["mean", "std", "min", "max"]].round(3).to_string())
    print("missing share:", X.isna().mean().round(3)[X.isna().mean() > 0].to_dict())
    leakage_test()
