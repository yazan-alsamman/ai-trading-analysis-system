"""INTRA-5 diagnostics (no-cap book): where do the losses / drawdowns come from? Writes reports/intra5_diag.md."""
import numpy as np, pandas as pd
from tsr import config, intra5
R = pd.read_parquet(config.DATA / "processed" / "intra5_rows.parquet")
p = np.load(config.DATA / "processed" / "intra5_scores_trail12.npy"); R["score"] = p
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3: continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
B = R[sel].sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx").reset_index(drop=True)
# open same-side / opposite positions at entry, n-th signal of the day
same, opp = [], []
ei, xi, sd = B.entry_idx.to_numpy(), B.exit_idx.to_numpy(), B.side.to_numpy()
for k in range(len(B)):
    o = (ei[:k] <= ei[k]) & (xi[:k] >= ei[k])
    same.append(int((o & (sd[:k] == sd[k])).sum())); opp.append(int((o & (sd[:k] != sd[k])).sum()))
B["same_open"], B["opp_open"] = same, opp
B["nth"] = B.groupby("d").cumcount() + 1
B["nth_side"] = B.groupby(["d", "side"]).cumcount() + 1
B["per"] = np.where(B.entry_time.dt.year >= 2024, "2024-26", "2017-23")
B["hour_ny"] = B.entry_time.dt.tz_convert("America/New_York").dt.hour
out = []
def tab(name, col, bins=None, labels=None):
    x = pd.cut(B[col], bins, labels=labels) if bins is not None else B[col]
    t = B.groupby([x, "per"], observed=True).r.agg(["size", "mean"]).unstack("per").round(3)
    out.append(f"\n## {name}\n" + t.to_markdown())
tab("n-th signal of the day", "nth", [0, 1, 2, 3, 5, 10, 99], ["1", "2", "3", "4-5", "6-10", "11+"])
tab("n-th signal of the day on the SAME side", "nth_side", [0, 1, 2, 3, 5, 10, 99], ["1", "2", "3", "4-5", "6-10", "11+"])
tab("same-side positions already open", "same_open", [-1, 0, 2, 5, 10, 99], ["0", "1-2", "3-5", "6-10", "11+"])
tab("opposite positions already open", "opp_open", [-1, 0, 2, 99], ["0", "1-2", "3+"])
B["sq"] = B.groupby("m").score.rank(pct=True)
tab("score rank within month", "sq", [0, .25, .5, .75, .9, 1], ["0-25%", "25-50", "50-75", "75-90", "90-100"])
tab("candidate type (0 pullback, 1 level)", "ctype"); tab("with trigger side", "with_trigger")
tab("hour NY", "hour_ny", [-1, 2, 7, 11, 14, 17, 24], ["18-02*", "3-7", "8-11", "12-14", "15-17", "18-23"])
# daily view 2024-26
D = B[B.per == "2024-26"].groupby("d").agg(n=("r", "size"), R=("r", "sum"), one_side=("side", lambda s: abs(s.sum()) == len(s)))
D["nb"] = pd.cut(D.n, [0, 3, 6, 10, 20, 99], labels=["1-3", "4-6", "7-10", "11-20", "21+"])
out.append("\n## Days 2024-26 by number of trades (R per day)\n" + D.groupby("nb", observed=True).R.agg(["size", "mean", "std", "min", "max", "sum"]).round(2).to_markdown())
out.append("\nshare of days with all trades on one side: %.2f" % D.one_side.mean())
# trailing switch: trade month M only if the previous 3 months' avg R > 0
Mo = B.groupby("m").r.agg(["size", "sum", "mean"])
Mo["prev3"] = Mo["sum"].rolling(3).sum().shift(1) / Mo["size"].rolling(3).sum().shift(1)
for per, lo in (("2024-26", "2024-01"), ("2017-23", "2017-07")):
    g = Mo[Mo.index >= pd.Period(lo, "M")] if per == "2024-26" else Mo[(Mo.index >= pd.Period(lo, "M")) & (Mo.index < pd.Period("2024-01", "M"))]
    out.append(f"\nswitch (prev 3m avg R > 0) {per}: always {g['sum'].sum():.1f}R | switched {g.loc[g.prev3 > 0, 'sum'].sum():.1f}R on {int((g.prev3 > 0).sum())}/{len(g)} months")
Mo2 = Mo[Mo.index >= pd.Period("2025-01", "M")]
out.append("\n## Monthly 2025-26 (no cap, R)\n" + Mo2.round(3).to_markdown())
open(config.REPORTS / "intra5_diag.md", "w", encoding="utf-8").write("# INTRA-5 diagnostics (no-cap book)\n" + "\n".join(out))
print("\n".join(out))
