"""INTRA-F Phase H (docs/INTRA_F.md): the frozen SEPARATE / TOP-7 spec walk-forward on 2017 → 2026, with the literal $15 stop
and with a 0.9 × H1 ATR stop. Descriptive. Writes reports/intra_f_h.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
base_src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
base_src = (base_src.replace("intra_f_a2_rows.parquet", "intra_f_h_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_h_fam.parquet")
            .replace('SCORED = pd.period_range("2025-01", "2025-12", freq="M")', 'SCORED = pd.period_range("2016-06", "2026-11", freq="M")')
            .replace('TRADED = pd.period_range("2025-04", "2025-12", freq="M")', 'TRADED = pd.period_range("2017-01", "2026-11", freq="M")'))
ATR_PATCH = 'R["m"] = R.entry_time'
out, yrs = [], []
for var in ("$15", "0.9 ATR"):
    src = base_src
    if var == "0.9 ATR":
        src = src.replace(ATR_PATCH, 'R["r"] = R["r_atr"]; R["exit_idx"] = R["exit_idx_atr"]\n' + ATR_PATCH, 1)
    ns = {}
    exec(src, ns)
    R, FIVE = ns["R"], ns["FIVE"]
    allrows, parts = [], []
    for f in FIVE:
        X, feats = ns["rows"]([f]); p = ns["score"](X, feats)
        allrows.append(X.assign(score=p, fam=f)); parts.append(ns["select"](X, p, 5).assign(fam=f))
        print(var, f, "scored", flush=True)
    ALL = pd.concat(allrows, ignore_index=True)
    SEP = ns["one_side"](pd.concat(parts, ignore_index=True))
    U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    TOP = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7))
    for book, B in (("SEPARATE", SEP), ("TOP-7", TOP)):
        B = B.assign(y=B.entry_time.dt.year)
        for y, g in list(B.groupby("y")) + [("2017-23", B[B.y <= 2023]), ("2024-26", B[B.y >= 2024]), ("ALL 2017-26", B)]:
            days = sorted(R[R.entry_time.dt.year.isin([y] if isinstance(y, (int, np.integer)) else
                                                      (range(2017, 2024) if y == "2017-23" else range(2024, 2027) if y == "2024-26" else range(2017, 2027)))].d.unique())
            day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum()
            n = len(g)
            yrs.append({"stop": var, "book": book, "year": str(y), "picks/day": n / max(len(days), 1), "R": g.r.mean(),
                        "t": g.r.mean() / (g.r.std() / np.sqrt(n)) if n > 2 else np.nan, "totR": g.r.sum(),
                        "maxDD R": (eq - eq.cummax()).min(), "corr INTRA-5": day.corr(I5.reindex(days, fill_value=0.0))})
T = pd.DataFrame(yrs)
md = ["# INTRA-F Phase H — the frozen spec on 2017 → 2026 (descriptive)\n",
      "Pre-registration: docs/INTRA_F.md (Phase H). One run. $15 = literal stop (3–7 H1 ATR in 2017-23); 0.9 ATR = the same "
      "stop size relative to volatility as $15 since late 2025.\n"]
for (var, book), g in T.groupby(["stop", "book"], sort=False):
    md += [f"\n## {book}, stop {var}\n", g.drop(columns=["stop", "book"]).round(3).to_markdown(index=False)]
(config.REPORTS / "intra_f_h.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
