"""AMEND6: risk share s of the 3-engine book next to the reference, chosen on A (2019-2023) only; 2024-26 shown as info."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .unified_amend4 import FAMS, WIN, books, metrics
from .unified_book_build import eq_risk
from .unified_scorecard import reference
from .unified_stage0 import DEST, PLAN

AMEND6 = PLAN.parent / "UNIFIED_ENGINE_PLAN_AMEND6.md"
CHOICES = [0.10, 0.20, 0.30, 0.50, "adaptive"]


def combine(ref: pd.Series, three: pd.Series, s) -> pd.Series:
    days = ref.index; per = days.to_period("M"); out = pd.Series(0.0, index=days)
    for M in pd.period_range("2018-01", days[-1].to_period("M"), freq="M"):
        cur = per == M
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        h = (days >= a) & (days < z)
        sr, s3 = ref[h].std(), three[h].std()
        ok = h.sum() >= 120 and sr > 0 and s3 > 0
        if s == "adaptive":
            if ok:
                shr, sh3 = max(ref[h].mean() / sr, 0), max(three[h].mean() / s3, 0)
                sv = sh3 / (shr + sh3) if shr + sh3 > 0 else 0.5
            else:
                sv = 0.5
        else:
            sv = s
        if ok:
            out[cur] = (1 - sv) * ref[cur] / sr + sv * three[cur] / s3
        else:
            out[cur] = (1 - sv) * ref[cur] + sv * three[cur]
    return out


def main() -> None:
    sha = verify(PLAN); s6 = verify(AMEND6)
    b = load()
    ref = reference(b)
    P = pd.read_parquet(DEST / "amend4_selected.parquet")
    three = eq_risk(books(P).reindex(ref.index, fill_value=0.0))
    rows = [{"choice": "REFERENCE alone", **metrics(ref)}]
    for c in CHOICES:
        rows.append({"choice": f"s={c}", **metrics(combine(ref, three, c))})
    R = pd.DataFrame(rows)
    col = "A 2019-23 (info) sharpe"
    cand = R.iloc[1:].reset_index(drop=True)
    best = cand[col].max()
    chosen = next(f"s={c}" for c in CHOICES if cand.loc[cand["choice"] == f"s={c}", col].iloc[0] >= best - 0.05)
    pd.set_option("display.width", 220)
    show = ["choice"] + [f"{w} sharpe" for w in ("A 2019-23 (info)", "2024-01..2025-06", "2025-07..2026-11", "2024-01..2026-11")] \
        + [f"{w} win_months%" for w in ("2024-01..2025-06", "2025-07..2026-11")]
    print(R[show].round(3).to_string(index=False))
    print("CHOSEN on A:", chosen)
    R.assign(chosen=R["choice"] == chosen).to_csv(REPORTS / "unified_amend6_weights.csv", index=False)
    log_run("UNIFIED_AMEND6", "finished", plan=sha[:12], amend6=s6[:12], chosen=chosen)


if __name__ == "__main__":
    main()
