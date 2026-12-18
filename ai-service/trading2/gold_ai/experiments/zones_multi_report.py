"""Report for zones v2 on many markets (run zones_multi first). Writes reports/zones_multi.txt."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .zones_multi import MARKETS, out_dir

P = {"2018-2022": ("2018-01", "2022-12"), "2023": ("2023-01", "2023-12"), "2024-2025H1": ("2024-01", "2025-06"),
     "2025H2-2026/11": ("2025-07", "2026-11"), "2024-2026/11": ("2024-01", "2026-11")}


def main() -> None:
    rows, daily = [], {}
    for s in MARKETS:
        t = pd.read_parquet(out_dir(s) / "multi_preds.parquet")
        t["tday"] = pd.to_datetime(t["tday"])
        ic = t.groupby("month").apply(lambda d: d["pred_w6"].corr(d["r"], method="spearman"), include_groups=False)
        k = t[t["keep"]]
        daily[s] = k.groupby("tday")["r"].sum()
        row = {"market": s, "raw_R_all": t["r"].mean(), "cost_share_of_stop": t["cost_r"].median(), "IC": ic.mean()}
        for pn, (a, z) in P.items():
            q = k[(k["month"] >= pd.Period(a)) & (k["month"] <= pd.Period(z))]
            row[f"{pn} n"] = len(q)
            row[f"{pn} R/trade"] = q["r"].mean() if len(q) else np.nan
        rows.append(row)
    R = pd.DataFrame(rows).set_index("market")
    D = pd.DataFrame(daily).fillna(0.0)
    D = D[(D.index >= "2024-01-01") & (D.index <= "2026-11-05")]
    days = D.index
    port = {"GOLD only": D["GOLD"], "all 11 markets": D.sum(axis=1), "all except GOLD": D.drop(columns="GOLD").sum(axis=1)}
    lines = ["Zones v2 on 11 markets, same setup as gold (W6 pred>0.1 + H1 trend, base exits). R per trade after costs.",
             R.round(3).to_string(), "", "Portfolio 2024-01..2026-11 (1R per trade, every market):"]
    for n, d in port.items():
        lines.append(f"  {n}: total {d.sum():.1f}R, Sharpe {d.mean() / d.std() * np.sqrt(252):.2f}, "
                     f"max drawdown {(d.cumsum() - d.cumsum().cummax()).min():.1f}R")
    lines.append("\nDaily correlation with GOLD 2024-2026/11: " + ", ".join(
        f"{c} {D[c].corr(D['GOLD']):.2f}" for c in D.columns if c != "GOLD"))
    txt = "\n".join(lines)
    (REPORTS / "zones_multi.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
