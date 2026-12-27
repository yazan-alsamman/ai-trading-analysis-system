"""Ceiling test for other markets' information (owner request 2026-12-12).

Question: do other markets add learnable information to the pools candidates beyond the current features?
New features at the decision minute (gold bar m complete; a driver bar with the same open time closes with it):
  for SILVER, DXY, EURUSD, USDJPY, USSPX500, USNDAQ100:
    z-move over 15 / 60 / 240 min (log move / (std of 1-min log returns over the past 1440 bars * sqrt(n))), x side
  gold residual vs silver and vs DXY over 60 min (gold z60 - driver z60), x side
  rolling 240-min correlation of 1-min returns: gold-DXY, gold-SPX (not signed)
Driver closes: bad ticks removed (1-min move > 10x its past 60-min median absolute move -> price held),
put on the gold grid with the last value at most 2 minutes old (same rule as candidate round 8).

Tests (same candidates, label, LightGBM settings as the pools model; 1 seed):
  ceiling = 5-fold CV by whole weeks inside a period, 3 fold shuffles averaged: base / base+markets /
            base+markets shuffled within month (placebo: same columns, no real link)
  walk-forward W12 from 2023-01: base / base+markets
Leak test first: features computed on data cut at T equal the full-data features for every candidate before T.
Run: python -m gold_ai.experiments.mp_xmkt -> reports/mp_xmkt.txt
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import DRIVERS_ROOT, PKG, REPORTS
from .cand_lab import load
from .mp_diag import ic, walk
from .mp_train import PARAMS

SRC = PKG / "datasets" / "model_pools"
KEY = "OPEN-SEMI-HOLDOUT"
SYMS = ["SILVER", "DXY", "EURUSD", "USDJPY", "USSPX500", "USNDAQ100"]
P24 = ("2024-01-01", "2026-12-31")
P18 = ("2018-01-01", "2023-12-31")


def read_driver(sym: str) -> pd.Series:
    parts = [pd.read_parquet(DRIVERS_ROOT / sub / f"{sym}_M1.parquet", columns=["close"])
             for sub in ("processed/drivers", "lockbox/drivers")]
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d.index = d.index.as_unit("ns")
    return guard(d, through="SEMI_HOLDOUT", key=KEY, purpose=f"MP cross-market ceiling test [{sym}]")["close"]


def clean_on_grid(d: pd.Series, grid: pd.DatetimeIndex) -> np.ndarray:
    r = np.log(d).diff()
    med = r.abs().rolling(60, min_periods=20).median().shift(1)
    d = d.where(~(r.abs() > 10 * med)).ffill()
    return d.reindex(grid.as_unit("ns"), method="ffill", tolerance=pd.Timedelta(minutes=2)).to_numpy()


def zmove(x: np.ndarray, n: int) -> np.ndarray:
    lx = pd.Series(np.log(x))
    sd = lx.diff().rolling(1440, min_periods=600).std().shift(1) * np.sqrt(n)
    return ((lx - lx.shift(n)) / sd).to_numpy()


def features(gold_close: np.ndarray, grid: pd.DatetimeIndex, drivers: dict, m: np.ndarray, side: np.ndarray) -> pd.DataFrame:
    F = {}
    g60 = zmove(gold_close, 60)
    gr = pd.Series(np.log(gold_close)).diff()
    for sym in SYMS:
        x = clean_on_grid(drivers[sym], grid)
        for n in (15, 60, 240):
            F[f"{sym}_z{n}"] = side * zmove(x, n)[m]
        xr = pd.Series(np.log(x)).diff()
        if sym in ("SILVER", "DXY"):
            F[f"gold_vs_{sym}_60"] = side * (g60 - zmove(x, 60))[m]
        if sym in ("DXY", "USSPX500"):
            F[f"corr_{sym}_240"] = gr.rolling(240, min_periods=120).corr(xr).to_numpy()[m]
    return pd.DataFrame(F).replace([np.inf, -np.inf], np.nan).astype(np.float32)


def ceiling(X: pd.DataFrame, y: np.ndarray, r: np.ndarray, t: pd.Series, per: tuple, seeds=(1, 2, 3)) -> float:
    m = ((t >= per[0]) & (t <= per[1])).to_numpy()
    idx = np.flatnonzero(m)
    wk = t[m].dt.to_period("W").astype(str).to_numpy()
    uw = np.unique(wk)
    vals = []
    for s in seeds:
        fold_of = dict(zip(np.random.default_rng(s).permutation(uw), np.arange(len(uw)) % 5))
        f = np.array([fold_of[w] for w in wk])
        p = np.full(len(y), np.nan)
        for k in range(5):
            tr, te = idx[f != k], idx[f == k]
            p[te] = lgb.LGBMRegressor(random_state=1, **PARAMS).fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
        vals.append(ic(t, p, r, per)[0])
    return float(np.mean(vals)), float(np.std(vals))


def main() -> None:
    cand = pd.read_parquet(SRC / "cands.parquet")
    X = pd.read_parquet(SRC / "features.parquet")
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    t = pd.to_datetime(cand["tday"])
    month = t.dt.to_period("M")
    y, r = cand["label"].to_numpy(), cand["r"].to_numpy()
    m, side = cand["m"].to_numpy(), cand["side"].to_numpy().astype(float)

    b = load()
    grid, gc = b.index, b["close"].to_numpy(np.float64)
    drivers = {s: read_driver(s) for s in SYMS}
    XM = features(gc, grid, drivers, m, side)
    print("cross features built:", XM.shape, "missing share:", XM.isna().mean().round(3).to_dict(), flush=True)

    # leak test: cut everything at T, recompute, compare candidates before T
    lines = []
    for T in ("2024-06-12 14:00", "2025-09-03 09:30"):
        Tn = pd.Timestamp(T, tz="UTC")
        n = int(np.searchsorted(grid, Tn))
        keep = m < n - 1
        cut = {s: d[d.index < Tn] for s, d in drivers.items()}
        XC = features(gc[:n], grid[:n], cut, m[keep], side[keep])
        a, c = XM[keep].to_numpy(), XC.to_numpy()
        same = np.isclose(a, c, rtol=1e-5, atol=1e-6, equal_nan=True).all()
        lines.append(f"leak test cut at {T}: {keep.sum()} candidates before the cut, identical = {same}")
        print(lines[-1], flush=True)
        if not same:
            raise SystemExit("leak test failed")

    XB = X
    XA = pd.concat([X, XM], axis=1)
    rng = np.random.default_rng(7)
    XS = XM.copy()
    for mo, ix in pd.Series(np.arange(len(XM))).groupby(month.to_numpy()).groups.items():
        ix = np.asarray(ix)
        XS.iloc[ix] = XM.iloc[rng.permutation(ix)].to_numpy()
    XP = pd.concat([X, XS], axis=1)

    rows = []
    for per in (P24, P18):
        for nm, XX in (("base (current features)", XB), ("base + other markets", XA),
                       ("base + other markets SHUFFLED (placebo)", XP)):
            mu, sd = ceiling(XX, y, r, t, per)
            rows.append({"test": "ceiling (CV by weeks)", "set": nm, "period": f"{per[0][:4]}-{per[1][2:4]}",
                         "IC": mu, "sd over shuffles": sd})
            print(rows[-1], flush=True)
    for nm, XX in (("base (current features)", XB), ("base + other markets", XA)):
        p = walk(XX, y, month)
        a, bpos, lift = ic(t, p, r, P24)
        rows.append({"test": "walk-forward W12", "set": nm, "period": "2024-26", "IC": a, "IC>0 months": bpos,
                     "top20 lift": lift})
        print(rows[-1], flush=True)

    # single cross features: monthly IC vs trade R
    single = []
    for col in XM.columns:
        v = XM[col].to_numpy(dtype=float)
        single.append({"feature": col, "IC 2018-23": ic(t, v, r, P18)[0], "IC 2024-26": ic(t, v, r, P24)[0]})
    S = pd.DataFrame(single).sort_values("IC 2024-26", key=np.abs, ascending=False)
    pd.set_option("display.width", 220)
    txt = "\n".join(lines + ["", pd.DataFrame(rows).round(4).to_string(index=False), "",
                             "single cross features (monthly IC vs trade R):", S.round(4).to_string(index=False)])
    (REPORTS / "mp_xmkt.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
