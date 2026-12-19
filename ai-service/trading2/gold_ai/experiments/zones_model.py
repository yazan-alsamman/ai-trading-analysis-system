"""Zones v1 model: features at the decision minute + LightGBM retrained every month on the last W months.

Walk-forward like live trading: for each month M, train on trades that closed before M began and
started within the W months before M; predict M; take a trade when the prediction > THR.
At most MAX_OPEN positions at once (each risks 1R). Features are direction-relative (multiplied by side).
Run: python -m gold_ai.experiments.zones_model v2 -> gold_ai/datasets/zones_v2/preds.parquet, reports/zones_v2.txt
"""
from __future__ import annotations

import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..settings import REPORTS
from .zones_build import DATASETS, KEY, PURPOSE, SRC

GROUPS = {"PD": ("PDH", "PDL", "PDC"), "PW": ("PWH", "PWL"), "AS": ("ASH", "ASL"), "LD": ("LDH", "LDL"),
          "H4": ("H4H", "H4L"), "H1": ("H1H", "H1L"), "RND": ("RND",)}
WINDOWS, THRS, MAX_OPEN = (12, 6), (0.0, 0.1), 3
PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=100,
              feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=7)
ROUNDS = 300


def features(tr: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    m = tr["m"].to_numpy()
    s = tr["side"].to_numpy().astype(float)
    a = tr["atr"].to_numpy()
    c, h, l = (b[x].to_numpy(np.float64) for x in ("close", "high", "low"))
    f = pd.DataFrame(index=tr.index)
    f["is_break"] = (tr["kind"] == "break").astype(int)
    f["n_src"] = tr["n_src"]
    for g, names in GROUPS.items():
        bits = sum(1 << SRC.index(n) for n in names)
        f[f"src_{g}"] = ((tr["mask"].to_numpy() & bits) > 0).astype(int)
    f["zone_w"] = (tr["zhi"] - tr["zlo"]) / a
    f["risk_atr"] = tr["risk"] / a
    f["floored"] = tr["floored"].astype(int)
    f["rew_r"] = (tr["tgt"] - tr["fill"]).abs() / tr["risk"]
    f["has_next"] = tr["has_next"].astype(int)
    f["conf_bars"] = tr["m"] - tr["k"]
    for n in (5, 15, 60, 240):
        f[f"ret{n}"] = s * (c[m] - c[np.maximum(m - n, 0)]) / a
    for n in (15, 60):
        hi = pd.Series(h).rolling(n, min_periods=1).max().to_numpy()
        lo = pd.Series(l).rolling(n, min_periods=1).min().to_numpy()
        f[f"rng{n}"] = (hi[m] - lo[m]) / a
    g = b.groupby("tday")
    dopen = g["open"].transform("first").to_numpy()
    dhi = g["high"].cummax().to_numpy()
    dlo = g["low"].cummin().to_numpy()
    drng = b.groupby("tday").agg(hi=("high", "max"), lo=("low", "min"))
    atr_d = (drng.hi - drng.lo).rolling(20, min_periods=5).mean().shift(1)
    ad = atr_d.reindex(b["tday"]).to_numpy()[m]
    f["day_move"] = s * (c[m] - dopen[m]) / ad
    span = np.maximum(dhi[m] - dlo[m], 1e-9)
    pos = (c[m] - dlo[m]) / span
    f["day_pos"] = np.where(s > 0, pos, 1 - pos)
    f["day_rng"] = (dhi[m] - dlo[m]) / ad
    f["atr_ratio"] = a * 24 / ad
    f["atr_bp"] = a / c[m] * 1e4
    hc = b["close"].resample("1h").last().dropna()
    for span_h in (20, 50):
        e = hc.ewm(span=span_h, adjust=False).mean()
        e.index = e.index + pd.Timedelta(hours=1)
        ev = e.reindex(b.index, method="ffill").to_numpy()
        f[f"ema{span_h}_dist"] = s * (c[m] - ev[m]) / a
        f[f"ema{span_h}_slope"] = s * (ev[m] - ev[np.maximum(m - 360, 0)]) / a
    tv = b["tick_volume"].to_numpy(np.float64)
    tv15 = pd.Series(tv).rolling(15, min_periods=1).sum()
    f["tv_surge"] = (tv15 / tv15.rolling(1440, min_periods=60).mean()).to_numpy()[m]
    f["ny_mod"] = b["ny_mod"].to_numpy()[m]
    f["tdow"] = b["tdow"].to_numpy()[m]
    f["n_today"] = tr.groupby("tday").cumcount().to_numpy()
    return f


def take(day_trades: pd.DataFrame, pick: np.ndarray) -> np.ndarray:
    """Time-ordered, at most MAX_OPEN open at once."""
    keep = np.zeros(len(day_trades), bool)
    open_until: list[int] = []
    j, xi = day_trades["j"].to_numpy(), day_trades["xi"].to_numpy()
    for i in np.argsort(j, kind="stable"):
        if not pick[i]:
            continue
        open_until = [x for x in open_until if x > j[i]]
        if len(open_until) < MAX_OPEN:
            keep[i] = True
            open_until.append(xi[i])
    return keep


def daily_stats(t: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    d = t.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
    mo = d.groupby(d.index.to_period("M")).sum()
    return {"trades": len(t), "r_trade": t["r"].mean() if len(t) else np.nan, "total_r": d.sum(),
            "sharpe": d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan,
            "pos_months": (mo > 0).mean(), "max_dd": (d.cumsum() - d.cumsum().cummax()).min()}


def main(name: str = "v1") -> None:
    t0 = time.time()
    OUT = DATASETS / f"zones_{name}"
    tr = pd.read_parquet(OUT / "trades.parquet").sort_values("j").reset_index(drop=True)
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (features)"))
    X = features(tr, b)
    y = tr["r"].clip(-1.2, 5.0)
    tr["month"] = pd.to_datetime(tr["tday"]).dt.to_period("M")
    tx = b.index.as_unit("ns").asi8
    tr["exit_ns"] = tx[tr["xi"].to_numpy()]
    months = sorted(tr["month"].unique())
    preds = {}
    for W in WINDOWS:
        p = pd.Series(np.nan, index=tr.index)
        for M in months:
            if M < months[0] + W:
                continue
            start_ns = pd.Timestamp(M.start_time).tz_localize("America/New_York").tz_convert("UTC").value
            tr_m = (tr["month"] >= M - W) & (tr["month"] < M) & (tr["exit_ns"] < start_ns)
            te_m = tr["month"] == M
            if tr_m.sum() < 500 or not te_m.any():
                continue
            mdl = lgb.train(PARAMS, lgb.Dataset(X[tr_m], y[tr_m]), ROUNDS)
            p[te_m] = mdl.predict(X[te_m])
        preds[W] = p
        tr[f"pred_w{W}"] = p
    tr.to_parquet(OUT / "preds.parquet")

    lines = [f"Zones {name}, monthly retrain, {len(tr)} trades, built {time.time() - t0:.0f}s", ""]
    allday = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    test0 = min(months) + max(WINDOWS)
    span = {"2018-2023": ("2018-01", "2023-12"), "2024-2025H1": ("2024-01", "2025-06"),
            "2025H2-2026": ("2025-07", "2026-11"), "last12m": ("2025-11", "2026-11"), "ALL": (str(test0), "2026-11")}
    res = []
    for pol, sel in [("ALL trades (no model)", None)] + [(f"W{W} thr{thr}", (W, thr)) for W in WINDOWS for thr in THRS]:
        if sel is None:
            pick = np.ones(len(tr), bool)
        else:
            pick = (tr[f"pred_w{sel[0]}"] > sel[1]).to_numpy()
        keep = take(tr, pick)
        k = tr[keep]
        for pn, (a_, z_) in span.items():
            q = k[(k["month"] >= pd.Period(a_)) & (k["month"] <= pd.Period(z_))]
            days = allday[(allday >= pd.Period(a_).start_time) & (allday <= pd.Period(z_).end_time)]
            st = daily_stats(q, days)
            res.append({"policy": pol, "period": pn, **st})
        yr = k[k["month"] >= test0].groupby(pd.to_datetime(k["tday"]).dt.year)["r"].agg(["size", "mean", "sum"])
        lines.append(f"{pol}: by year\n{yr.round(3).to_string()}\n")
    R = pd.DataFrame(res)
    lines.append(R.round(3).to_string())
    for W in WINDOWS:
        ok = tr[f"pred_w{W}"].notna()
        ic = tr[ok].groupby("month").apply(lambda d: d[f"pred_w{W}"].corr(d["r"], method="spearman"), include_groups=False)
        lines.append(f"\nW{W} monthly Spearman IC: mean {ic.mean():.4f}, positive months {(ic > 0).mean():.2f}, n={len(ic)}")
    txt = "\n".join(lines)
    (REPORTS / f"zones_{name}.txt").write_text(txt, encoding="utf-8")
    R.to_csv(REPORTS / f"zones_{name}_summary.csv", index=False)
    print(txt)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "v1")
