"""INTRA-F: daily-R correlations between the six sources (MODEL 5/day books and RAW trigger-side books), plus each source vs
INTRA-5 and the share of shared (minute, side) picks. Descriptive. Writes reports/intra_f_corr.md."""
import numpy as np
import pandas as pd

from tsr import config

src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
src = (src.replace("intra_f_a2_rows.parquet", "intra_f_e2m_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_e2m_fam.parquet")
       .replace('"COMPRESS", "PULLBACK"]', '"COMPRESS", "PULLBACK", "PREVBAR"]')
       .replace('SCORED = pd.period_range("2025-01", "2025-12", freq="M")', 'SCORED = pd.period_range("2025-01", "2026-11", freq="M")')
       .replace('TRADED = pd.period_range("2025-04", "2025-12", freq="M")', 'TRADED = pd.period_range("2025-04", "2026-11", freq="M")'))
ns = {}
exec(src, ns)
R, SIX = ns["R"], ns["FIVE"]
P = config.DATA / "processed"
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
model, raw = {}, {}
for f in SIX:
    X, feats = ns["rows"]([f])
    raw[f] = X[X.side == X.trig].drop_duplicates("i")
    model[f] = ns["one_side"](ns["select"](X, ns["score"](X, feats), 5))
    print(f, "done", flush=True)
pd.concat([b.assign(fam=f) for f, b in model.items()])[["fam", "i", "side", "entry_time", "r", "m", "d"]].to_parquet(P / "intra_f_family_books.parquet")
WINS = {"2025-04→12": ("2025-04", "2025-12"), "2026 (info)": ("2026-01", "2026-11")}
md = ["# INTRA-F — correlations between the six sources (daily R; $15 stop, no target)\n",
      "Descriptive. MODEL = each source's own C+D model, 5/day; RAW = every candidate on its trigger side. 2026 = information only.\n"]
for w, (lo, hi) in WINS.items():
    ms = pd.period_range(lo, hi, freq="M"); days = sorted(R[R.m.isin(ms)].d.unique())
    for lvl, books in (("MODEL (AI 5/day)", model), ("RAW (no filter)", raw)):
        D = pd.DataFrame({f: b[b.m.isin(ms)].groupby("d").r.sum().reindex(days, fill_value=0.0) for f, b in books.items()})
        C = D.corr()
        off = C.where(~np.eye(len(C), dtype=bool)).stack()
        D["INTRA-5"] = I5.reindex(days, fill_value=0.0)
        vs5 = D.corr()["INTRA-5"].drop("INTRA-5").rename("corr with INTRA-5")
        md += [f"\n## {w} — {lvl}\n", C.round(2).to_markdown(),
               f"\nAverage pairwise corr {off.mean():.2f} (min {off.min():.2f}, max {off.max():.2f}).\n", vs5.round(2).to_frame().T.to_markdown()]
    # overlap of model picks
    keys = {f: set(zip(b[b.m.isin(ms)].i, b[b.m.isin(ms)].side)) for f, b in model.items()}
    O = pd.DataFrame({a: {b: len(keys[a] & keys[b]) / max(len(keys[a]), 1) for b in SIX} for a in SIX}).T
    md += [f"\n## {w} — share of a source's MODEL picks (row) that another source (column) also picked\n", O.round(2).to_markdown()]
(config.REPORTS / "intra_f_corr.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
