"""Exports the LEVELS audit (book cut 2025-06-30) as JSON files {rows, meta} for the visual page.

Reads the same book and calendar as levels_audit.py and gold_ai/reports/levels_audit.json.
Run: python -m gold_ai.experiments.levels_audit_export -> gold_ai/reports/levels_page/*.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .common import decisions
from .levels_audit import BOOK, CUT, START, daily

OUT = REPORTS / "levels_page"
CODE = Path(__file__).read_text(encoding="utf-8")


def dump(name: str, rows: list[dict], what: str) -> None:
    meta = [{"label": "levels_audit_export.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": what}]
    (OUT / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    A = json.loads((REPORTS / "levels_audit.json").read_text(encoding="utf-8"))
    book = pd.read_parquet(BOOK)
    book = book[book.src == "P1"].copy()
    book["day"] = pd.to_datetime(book["day"])
    book = book[(book.day >= START) & (book.day <= CUT)]
    g = decisions()
    days = pd.DatetimeIndex(np.sort(pd.to_datetime(g["tday"]).unique()))
    days = days[(days >= START) & (days <= CUT)]
    d = daily(book, "r", days)
    src = "research/trials/out/t12_engine_trades.parquet (src=P1, 2019-01-01..2025-06-30); NY trading days of labels_v1"
    dump("daily", [{"day": k.strftime("%Y-%m-%d"), "r": round(float(v), 4), "cum_r": round(float(c), 3)}
                   for k, v, c in zip(d.index, d.to_numpy(), d.cumsum().to_numpy())], src)
    dump("years", [{"year": str(y), "trades": int(v["trades"]), "total_r": v["total_R"], "sharpe": v["sharpe"],
                    "r_per_risk": v["R_per_risk"]} for y, v in A["years"].items()], "gold_ai/reports/levels_audit.json (years)")
    names = {"2019-2023": "2019-2023", "2024-2025H1": "2024-2025H1", "ALL": "ALL"}
    rows = []
    for k, v in A["B"]["r"].items():
        gr = A["B"]["r_gross_ours"][k]
        lo, hi = (float(x) for x in v["ci95_day"])
        rows.append({"period": names[k], "trades": v["trades"], "r_per_risk": round(v["R_per_risk"], 4),
                     "r_per_risk_gross": round(gr["R_per_risk"], 4), "total_r": round(v["total_R"], 1),
                     "sharpe": round(v["sharpe"], 3), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4),
                     "top10_share": round(v["top10_days_share"], 3), "corr_gold": round(v["corr_gold"], 3),
                     "max_dd": round(v["max_dd_R"], 1), "max_n": int(v["max_N_dsr95"])})
    dump("periods", rows, "gold_ai/reports/levels_audit.json (B: book, r_gross_ours)")
    dump("dsr", [{"period": names[k], "n": int(n), "dsr": round(float(x), 4)}
                 for k, v in A["B"]["r"].items() for n, x in v["dsr"].items()], "gold_ai/reports/levels_audit.json (B.dsr)")
    a = A["A"]
    dump("parity", [{"trades": a["trades"], "same_exit_pct": round(a["same_exit_share"] * 100, 2),
                     "r_book": round(a["weighted_R_book"], 2), "r_ours": round(a["weighted_R_ours"], 2),
                     "rel_diff_pct": round(a["rel_diff"] * 100, 3), "max_year_diff": round(a["max_year_abs_diff"], 2)}],
         "gold_ai/reports/levels_audit.json (A)")
    print("written", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
