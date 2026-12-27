"""Causality check: candidates generated on data cut at T must equal those generated on the
full sample for every decision bar before T - 1 day (no future bar may change a past candidate)."""
import sys
sys.path.insert(0, "research/design/generator")
import pandas as pd  # noqa: E402
from generators import build_ctx, generate  # noqa: E402

S, T, E = pd.Timestamp("2019-01-01"), pd.Timestamp("2019-07-01"), pd.Timestamp("2019-12-31 23:59")
full = generate(build_ctx(start=S, end=E), verbose=False)
cut = generate(build_ctx(start=S, end=T), verbose=False)
lim = T - pd.Timedelta(days=1)
key = ["t", "setup", "side", "lvl", "lpx"]
full = full.assign(lvl=full["ev_level"].fillna(""), lpx=full["ev_level_px"].fillna(0).round(2))
cut = cut.assign(lvl=cut["ev_level"].fillna(""), lpx=cut["ev_level_px"].fillna(0).round(2))
a = full[full["t"] < lim].sort_values(key).reset_index(drop=True)
b = cut[cut["t"] < lim].sort_values(key).reset_index(drop=True)
print("rows before cut: full", len(a), "cut", len(b))
m = a.merge(b, on=key, how="outer", indicator=True, suffixes=("", "_c"))
print(m["_merge"].value_counts().to_string())
bad = m[m["_merge"] != "both"]
print(bad.groupby(["setup", "_merge"]).size().to_string() if len(bad) else "IDENTICAL keys")
both = m[m["_merge"] == "both"]
for col in ("pos", "atr_ref", "ev_level_px"):
    if col in both and col + "_c" in both:
        d = (both[col].astype(float) - both[col + "_c"].astype(float)).abs().max()
        print(col, "max abs diff", d)
