"""Descriptive (user 2026-12-03): is there a positive relation between the number of trades a day and that day's R?
TREND stored C+D TP2 book (2017-23, 2024->end), SWARM ARM F book (2026). Writes reports/day_count_vs_r.md."""
import numpy as np
import pandas as pd
from tsr import config
P = config.DATA / "processed"
T = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").rename(columns={"r_tp2": "r"})
S = pd.read_parquet(P / "intra_fx_step3_books.parquet"); S = S[S.book.str.startswith("ARM F")]
out = ["# Trades per day vs day R (descriptive)", ""]
for name, B, wins in (("TREND", T, {"2017-23": ("2017", "2023"), "2024->end": ("2024", "2026")}), ("SWARM", S, {"2026": ("2026", "2026")})):
    B = B.copy(); B["y"] = pd.to_datetime(B.d.astype(str)).dt.year
    for w, (a, b) in wins.items():
        g = B[(B.y >= int(a)) & (B.y <= int(b))]
        D = g.groupby("d").agg(n=("r", "size"), R=("r", "sum"), oneside=("side", lambda s: max((s > 0).mean(), (s < 0).mean())))
        bins = pd.cut(D.n, [0, 2, 5, 10, 20, 1000], labels=["1-2", "3-5", "6-10", "11-20", "21+"])
        tab = D.groupby(bins, observed=True).agg(days=("R", "size"), avg_day_R=("R", "mean"), win_days=("R", lambda x: (x > 0).mean()),
                                                 R_per_trade=("R", lambda x: x.sum()), total_R=("R", "sum"), worst_day=("R", "min"), best_day=("R", "max"))
        tab["R_per_trade"] = tab.R_per_trade / D.groupby(bins, observed=True).n.sum()
        tab["share of total R"] = tab.total_R / D.R.sum()
        sp = D.n.corr(D.R, method="spearman")
        out += [f"## {name} {w}: {len(D)} trading days with trades, Spearman(count, day R) = {sp:+.2f}, Pearson = {D.n.corr(D.R):+.2f}", "",
                tab.round(3).to_markdown(), ""]
(config.ROOT / "reports" / "day_count_vs_r.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
