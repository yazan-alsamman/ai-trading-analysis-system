"""INTRA-F Phase S (docs/INTRA_F.md): each of the six sources alone — RAW, SIMPLE (H4 trend), MODEL. Descriptive, one run.
Writes reports/intra_f_s.md."""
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
WINS = {"2024": ("2024-01", "2024-12"), "2025-04→12": ("2025-04", "2025-12"), "2026 (info)": ("2026-01", "2026-11")}


def stats(B, lo, hi):
    ms = pd.period_range(lo, hi, freq="M")
    g = B[B.m.isin(ms)]
    days = sorted(R[R.m.isin(ms)].d.unique())
    if len(g) < 3:
        return None
    day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"trades/day": len(g) / len(days), "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))),
            "totR": g.r.sum(), "maxDD R": mdd, "ret/DD": g.r.sum() / abs(mdd) if mdd < 0 else np.nan,
            "$ total (0.01)": 15 * g.r.sum(), "$ maxDD": 15 * mdd}


rows = []
for f in SIX:
    X, feats = ns["rows"]([f])
    raw = X[X.side == X.trig].drop_duplicates("i")
    simple = raw[raw.slope_h4 > 0]
    p = ns["score"](X, feats)
    model = ns["one_side"](ns["select"](X, p, 5))
    for lvl, B in (("RAW", raw), ("SIMPLE (H4 trend)", simple), ("MODEL (AI, 5/day)", model)):
        for w, (lo, hi) in WINS.items():
            st = stats(B, lo, hi)
            if st:
                rows.append({"source": f, "level": lvl, "window": w, **st})
    print(f, "done", flush=True)
T = pd.DataFrame(rows)
md = ["# INTRA-F Phase S — each source alone: RAW / SIMPLE (H4 trend) / MODEL ($15 stop, no target)\n",
      "Pre-registration: docs/INTRA_F.md (Phase S). Descriptive. 2026 = information only. $ at 0.01 lot ($15 per R).\n"]
for w in WINS:
    g = T[T.window == w].drop(columns="window")
    md += [f"\n## {w}\n", g.round(3).to_markdown(index=False)]
(config.REPORTS / "intra_f_s.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
