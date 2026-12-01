"""Checks on variant D (regression on R): placebos (P-SIDE / P-PICK, 20 seeds), drawdown location, by-year, 3-seed D."""
import sys
import numpy as np, pandas as pd
sys.argv = ["x"]
import importlib.util
spec = importlib.util.spec_from_file_location("imp", "scripts/intra5_improve.py")
from tsr import config, intra5
P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
def book_idx(p, per_day=5.0):
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3: continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        nd = int(tdays.reindex(months[k - 3:k]).sum())
        sel |= (R.m == M).to_numpy() & (p >= np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
    B = R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    return B
def st(B, lo="2024-01", hi="2026-12"):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    day = g.r.groupby(g.d).sum(); eq = day.cumsum(); dd = (eq - eq.cummax())
    return g.r.mean(), day.sum(), dd.min(), (dd.idxmin() if len(dd) else None)
pD = np.load(P / "intra5_scores_reg_s0.npy"); p0 = np.load(P / "intra5_scores_trail12.npy")
D = book_idx(pD); B0 = book_idx(p0)
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b = g.index; pair[a] = b; pair[b] = a
out = []
for name, B in (("V0", B0), ("D", D)):
    for per, lo, hi in (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"), ("2025-26", "2025-01", "2026-12")):
        a, tot, dd, when = st(B, lo, hi); out.append(f"{name} {per}: avgR {a:+.3f}  total {tot:+.1f}R  maxDD {dd:.1f}R (trough {when})")
# placebos for D, 2024-26
ps, pp = [], []
for seed in range(20):
    rng = np.random.default_rng(seed)
    idx = D.index.to_numpy(); flip = rng.random(len(idx)) < .5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx, flip)]]
    ps.append(Z[Z.m >= pd.Period("2024-01", "M")].r.mean())
    pick = []
    for M, g in D.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]; pp.append(Z[Z.m >= pd.Period("2024-01", "M")].r.mean())
out.append(f"D 2024-26 placebo P-SIDE median {np.median(ps):+.3f} q95 {np.quantile(ps,.95):+.3f} | P-PICK median {np.median(pp):+.3f} q95 {np.quantile(pp,.95):+.3f}")
# overlap of picks
k0 = set(zip(B0.entry_idx, B0.side)); kD = set(zip(D.entry_idx, D.side))
out.append(f"overlap D vs V0 picks: {len(k0 & kD)} of {len(kD)} D trades")
Y = pd.DataFrame({"V0": B0.groupby(B0.m.dt.year).r.mean(), "D": D.groupby(D.m.dt.year).r.mean(), "D n": D.groupby(D.m.dt.year).size()})
out.append("\n" + Y.round(3).to_markdown())
# what does D prefer?
for col in ("ctype", "with_trigger"):
    out.append(f"\nshare {col}: V0 {B0[col].mean():.2f}  D {D[col].mean():.2f}")
out.append(f"median sl_dist/ATR-scale proxy (risk $): V0 {B0.risk.median():.2f}  D {D.risk.median():.2f}")
D.drop(columns=[c for c in D.columns if c in intra5.FEAT and c not in ("side", "ctype", "with_trigger")]).to_parquet(P / "intra5_book_D.parquet")
open(config.REPORTS / "intra5_check_D.md", "w", encoding="utf-8").write("\n".join(out)); print("\n".join(out))
