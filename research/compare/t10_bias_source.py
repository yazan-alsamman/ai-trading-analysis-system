"""Descriptive (not a trial): where does trial 10's long / Asia / Sunday-night tilt come from?
A) raw candidate rows (no model), B) random-minute CONTROL rows (no family, no model), C) the model's picks.
MAIN period 2024-01 .. 2026-06."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
pd.set_option("display.width", 250)
O = "research/trials/out/"
D0, D1 = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-07-01")


def tag(d):
    d = d[(d.day >= D0) & (d.day < D1)].copy()
    ny = pd.DatetimeIndex(d.entry_time).tz_convert("America/New_York")
    h = ny.hour
    d["sess"] = np.select([(h >= 18) | (h < 3), h < 8], ["1 Asia", "2 London"], "3 NY")
    d["sun"] = ((ny.dayofweek == 6) | ((ny.dayofweek == 0) & (h < 3)))
    d["cell"] = np.where(d.side > 0, "L ", "S ") + d.sess + np.where(d.sun, " SUN", "")
    d["hold_h"] = (pd.DatetimeIndex(d.exit_time) - pd.DatetimeIndex(d.entry_time)).total_seconds() / 3600
    return d


R = tag(pd.read_parquet(O + "t10_rows.parquet", columns=["i", "family", "side", "with_trigger", "r", "p12", "entry_time", "exit_time", "day"]))
real = R[R.family != "CONTROL"]
pairs = real.drop_duplicates(["i", "side"])          # every (minute, side) candidate once
ctrl = R[R.family == "CONTROL"]
B = tag(pd.read_parquet(O + "t10_book_main.parquet")); BC = tag(pd.read_parquet(O + "t10_book_control.parquet"))


def tab(d, name):
    g = d.groupby(["side", "sess"]).agg(n=("r", "size"), R=("r", "mean"), hold_h=("hold_h", "median"))
    g["share%"] = g.n / g.n.sum() * 100
    return g.add_prefix(name + " ")


print("=== side x session: candidates (no model) | random minutes (no family) | model book | CONTROL book")
print(pd.concat([tab(pairs, "cand"), tab(ctrl, "rand"), tab(B, "book"), tab(BC, "ctrlbook")], axis=1).round(3).to_string())
print("\n=== Sunday night vs other nights (Asia only)")
for nm, d in (("cand", pairs), ("rand", ctrl), ("book", B), ("ctrlbook", BC)):
    a = d[d.sess == "1 Asia"]
    print(nm, a.groupby(["side", "sun"]).agg(n=("r", "size"), R=("r", "mean")).round(3).unstack().to_string().replace("\n", " | "))
print(f"\nshare of rows on Sunday night: cand {pairs.sun.mean():.1%}, rand {ctrl.sun.mean():.1%}, book {B.sun.mean():.1%}, ctrlbook {BC.sun.mean():.1%}")
print(f"long share: cand {(pairs.side > 0).mean():.1%}, book {(B.side > 0).mean():.1%}, ctrlbook {(BC.side > 0).mean():.1%}")

print("\n=== R by NY entry hour (random minutes, long side) and median hours held -> geometry effect")
c = ctrl.copy(); c["h"] = pd.DatetimeIndex(c.entry_time).tz_convert("America/New_York").hour
print(c[c.side > 0].groupby("h").agg(R=("r", "mean"), hold=("hold_h", "median")).round(2).T.to_string())
print(c[c.side < 0].groupby("h").agg(R=("r", "mean")).round(2).T.to_string())

print("\n=== does the model pick well INSIDE each cell? (book R vs candidate R in the same cell, and rank corr inside cell)")
rows = []
for cell, g in real[np.isfinite(real.p12)].groupby("cell"):
    b = B[B.cell == cell]
    q = g.p12.rank(pct=True)
    rows.append({"cell": cell, "cand n": len(g), "cand R": g.r.mean(), "top10% pred R": g.r[q >= 0.9].mean(),
                 "rank corr": spearmanr(g.p12, g.r).correlation, "book n": len(b), "book R": b.r.mean() if len(b) else np.nan})
print(pd.DataFrame(rows).set_index("cell").round(3).to_string())

print("\n=== decomposition of book R: cell mix (what the model chose) vs selection inside cells")
cellR = pairs.groupby("cell").r.mean()
mix_only = B.cell.map(cellR).mean()
print(f"all candidates R {pairs.r.mean():+.3f} | if book had the same cells but random picks inside them {mix_only:+.3f} | book {B.r.mean():+.3f}")
print(f"  -> from choosing WHERE (cell mix): {mix_only - pairs.r.mean():+.3f}; from choosing WHICH inside the cell: {B.r.mean() - mix_only:+.3f}")
B["fam_nat"] = B.merge(real[["i", "side", "family", "with_trigger"]], on=["i", "side", "family"], how="left").with_trigger.to_numpy()
print("\n=== book long Asia by family (n, R)")
la = B[(B.side > 0) & (B.sess == "1 Asia")]
print(la.groupby("family").agg(n=("r", "size"), R=("r", "mean"), sun=("sun", "mean")).round(3).to_string())
print("\n=== how the model sees time: mean prediction of candidates by side x session per year (p12)")
real2 = real[np.isfinite(real.p12)].copy(); real2["y"] = real2.day.dt.year
print(real2.groupby(["y", "side", "sess"]).p12.mean().unstack([1, 2]).round(3).to_string())
