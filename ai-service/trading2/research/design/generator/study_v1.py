"""Evaluate the recommended v1 catalogue on DEV (after study.py). Also rewrites setup_stats.csv
with day-clustered t-stats. Outputs: out/v1_*.csv, out/v1_summary.txt"""
import sys
sys.path.insert(0, "research/design/generator")
import numpy as np, pandas as pd  # noqa: E402,E401
from generators import build_ctx, dedup, generate_v1  # noqa: E402
from study import attach, summarize  # noqa: E402

OUT = "research/design/generator/out"
ctx = build_ctx()
ndays = ctx.m.index.normalize().nunique()
r = pd.read_parquet(f"{OUT}/random_dev.parquet"); r = r[r["traded"]]
allc = pd.read_parquet(f"{OUT}/candidates_dev.parquet"); allc = allc[allc["traded"]]
st, _ = summarize(allc, r, ["setup"], ndays)
st.insert(1, "family", st["setup"].map(allc.groupby("setup")["family"].first()))
st.sort_values("lift_g", ascending=False).to_csv(f"{OUT}/setup_stats.csv", index=False, float_format="%.4f")
del allc

c = attach(ctx, generate_v1(ctx))
c = c[c["traded"]].reset_index(drop=True)
lines = [f"v1 raw traded/day {len(c) / ndays:.1f}"]
dd = dedup(c)
lines.append(f"v1 dedup/day {len(dd) / ndays:.1f}")
lines.append("dedup per day quantiles: " + str(dd.groupby('day').size().quantile([.05, .25, .5, .75, .95]).round(0).to_dict()))
s1, _ = summarize(c, r, ["setup"], ndays)
s1.sort_values("lift_g", ascending=False).to_csv(f"{OUT}/v1_setup_stats.csv", index=False, float_format="%.4f")
for nm, d, keys in (("raw", c.assign(all="v1_raw"), ["all"]), ("dedup", dd.assign(all="v1_dedup"), ["all"]),
                    ("dedup_session", dd, ["session"]), ("dedup_year", dd, ["year"]),
                    ("dedup_nconf", dd.assign(nconf=np.minimum(dd["ev_n_conf"], 4)), ["nconf"])):
    s, _ = summarize(d, r, keys, ndays)
    s.to_csv(f"{OUT}/v1_{nm}.csv", index=False, float_format="%.4f")
    lines.append(f"\n## {nm}\n" + s.drop(columns=["yrs"]).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
dd.to_parquet(f"{OUT}/v1_dedup_dev.parquet")
txt = "\n".join(lines)
open(f"{OUT}/v1_summary.txt", "w").write(txt)
print(txt)
