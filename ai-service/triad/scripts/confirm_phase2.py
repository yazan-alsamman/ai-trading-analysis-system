"""CONFIRM phase 2 (docs/CONFIRM.md): candle-shape features on M5 / M15 / H1 (last COMPLETED bars at the signal close) added to
the INTRA-5 C+D model (3-seed regression, 12-month window, 5/day threshold, no cap). Compared with C+D without them.
Writes reports/confirm_phase2.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index
P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
t_close = idx[R.i.to_numpy()] + pd.Timedelta(minutes=1)
s = R.side.to_numpy()
NEW = []
for tf, minutes in (("m5", 5), ("m15", 15), ("h1", 60)):
    b = bars.resample(f"{minutes}min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    rng = np.maximum(h - l, 1e-9)
    k = b.index.searchsorted(t_close - pd.Timedelta(minutes=minutes), side="right") - 1      # last bar with end <= signal close
    k = np.clip(k, 1, len(b) - 1)
    k1 = k - 1
    body = (c[k] - o[k]) / rng[k] * s
    up_w = (h[k] - np.maximum(o[k], c[k])) / rng[k]; lo_w = (np.minimum(o[k], c[k]) - l[k]) / rng[k]
    wick_with = np.where(s > 0, lo_w, up_w); wick_against = np.where(s > 0, up_w, lo_w)   # rejection wick vs wick against
    pb = (c[k1] - o[k1]) * s
    engulf = ((c[k] - o[k]) * s > 0) & (pb < 0) & (np.abs(c[k] - o[k]) >= np.abs(c[k1] - o[k1]))
    pin = (wick_with >= 0.5) & (np.abs(c[k] - o[k]) / rng[k] <= 0.25)
    inside = (h[k] <= h[k1]) & (l[k] >= l[k1]); outside = (h[k] >= h[k1]) & (l[k] <= l[k1])
    run = np.zeros(len(k))
    for back in range(5):
        kk = np.clip(k - back, 0, None)
        withb = ((c[kk] - o[kk]) * s > 0)
        run = np.where((run == back) & withb, run + 1, run)
    feats = {f"{tf}_body": body, f"{tf}_wick_with": wick_with, f"{tf}_wick_against": wick_against, f"{tf}_engulf": engulf.astype(int),
             f"{tf}_pin": pin.astype(int), f"{tf}_inside": inside.astype(int), f"{tf}_outside": outside.astype(int),
             f"{tf}_run_with": run, f"{tf}_rng_atr": rng[k] / D["A"][R.i.to_numpy()]}
    for kname, v in feats.items():
        R[kname] = v; NEW.append(kname)
FEAT2 = intra5.FEAT + NEW
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()


def wf(seed):
    f = P / f"confirm_p2_scores_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    for M in months:
        tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(R.loc[tr, FEAT2], R.r[tr].clip(-1.2, 4.0)).predict(R.loc[te, FEAT2])
    np.save(f, p); print("seed", seed, flush=True)
    return p


p2 = np.nanmean(np.vstack([wf(0), wf(1), wf(2)]), axis=0)
p1 = np.load(P / "intra5_scores_regens.npy")


def book(p):
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
    return R[sel].assign(s_=p[sel]).sort_values(["entry_idx", "s_"], ascending=[True, False]).drop_duplicates("entry_idx")


def stats(B, lo, hi):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    days = pd.Index(sorted(R[(R.m >= pd.Period(lo, "M")) & (R.m <= pd.Period(hi, "M"))].d.unique()))
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))), "/day": len(g) / len(days), "totR": day.sum(),
            "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd)}


rows = []
for name, p in (("C+D (current)", p1), ("C+D + candle features", p2)):
    B = book(p)
    for per, lo, hi in (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"), ("2025-26", "2025-01", "2026-12")):
        rows.append({"model": name, "period": per, **stats(B, lo, hi)})
T = pd.DataFrame(rows)
piv = T.pivot(index="model", columns="period")
a, b = piv.loc["C+D (current)"], piv.loc["C+D + candle features"]
ok = b[("R", "2024-26")] > a[("R", "2024-26")] and b[("R", "2017-23")] > a[("R", "2017-23")] and b[("Sharpe(d)", "2024-26")] > a[("Sharpe(d)", "2024-26")]
# which candle features the model uses (gain importance of a model on the last 12 months)
tr = (R.m >= months[-1] - 12) & (R.m < months[-1])
mdl = LGBMRegressor(**PARAMS, random_state=0, importance_type="gain").fit(R.loc[tr, FEAT2], R.r[tr].clip(-1.2, 4.0))
imp = pd.Series(mdl.feature_importances_, index=FEAT2); imp = (imp / imp.sum() * 100).sort_values(ascending=False)
md = ["# CONFIRM phase 2 — candle-shape features in the INTRA-5 C+D model (one run)\n", piv.round(3).to_markdown(),
      f"\n**Gate (R up in both periods and 2024-26 Sharpe up): {'PASS' if ok else 'FAIL'}**",
      f"\nCandle features' share of total gain importance (last-12-month model): {imp[NEW].sum():.1f}%",
      "\n## Top 15 features by gain\n", imp.head(15).round(2).to_frame("gain %").to_markdown()]
(config.REPORTS / "confirm_phase2.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250); print("\n".join(md))
