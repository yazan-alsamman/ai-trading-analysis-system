"""Stage 0 (part 2, AMEND5 v4): one row per (family, pos, side) from stage0_source_rows (eligible only), NO merging across
families (v3 merged on identical R = outcome-dependent). fams/nlab = all families with a row at the same (pos, side). family -> class (M2)
mapping written BEFORE any training. Output: datasets/unified/trades.parquet, datasets/unified/family_class.csv."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .unified_stage0 import DEST, PLAN

CLASSES = [  # first match wins; patterns on 'ENGINE:family'
    ("levels_breaks", r"^LEVELS:|^ZONES:|^MODEL:(lvl_|.*_break$|pd_sweep|orb_)|^T_SWARM:LEVEL$"),
    ("trend_pullbacks", r"_dip_trend$|down_streak_trend|failed_break_trend|rsi|vwap_pullback|^T_SWARM:PULLBACK$|^T_TREND:"),
    ("momentum_extremes", r"tsmom|m15_impulse|x_extreme|drop_from_high_trend|autocorr_switch|^T_SWARM:(IMPULSE|DAYEXT|COMPRESS)$"),
    ("cross_time", r"_haven$|silver_gap|fix_|^T_SWARM:(SESSION|TIMEGRID|NEAR-INV)$"),
    ("r50_composite", r"r50_retouch|composite_macd"),
]


def klass(f: str) -> str:
    for name, pat in CLASSES:
        if re.search(pat, f):
            return name
    return "UNMAPPED"


def build_table(S: pd.DataFrame) -> pd.DataFrame:
    """Outcome-independent: row identity and labels depend only on (family, pos, side) and source order, never on R."""
    T = S.drop_duplicates(["family", "pos", "side"], keep="first").drop(columns=["eligible"]).copy()
    fams = T.groupby(["pos", "side"])["family"].agg(lambda s: tuple(sorted(set(s)))).rename("fams")
    T = T.join(fams, on=["pos", "side"])
    T["nlab"] = T["fams"].str.len()
    return T


def outcome_test(S: pd.DataFrame) -> int:
    """Build the table with true R and with R shuffled across rows; structure must be identical."""
    rng = np.random.default_rng(0); S2 = S.copy()
    for c in ("r_src", "r_par", "r_e0", "mfe", "mae", "x_e0", "why_e0"):
        S2[c] = S2[c].to_numpy()[rng.permutation(len(S2))]
    a = build_table(S).sort_values(["pos", "side", "family"], kind="stable").reset_index(drop=True)
    b = build_table(S2).sort_values(["pos", "side", "family"], kind="stable").reset_index(drop=True)
    cols = ["pos", "side", "family", "fams", "nlab"]
    return int(len(a) != len(b)) + int((a[cols] != b[cols]).any(axis=1).sum()) if len(a) == len(b) else -1


def main() -> None:
    sha = verify(PLAN); verify(PLAN.parent / "UNIFIED_ENGINE_PLAN_AMEND5.md")
    S = pd.read_parquet(DEST / "stage0_source_rows.parquet")
    S = S[S["eligible"]].copy()
    bad = outcome_test(S); print("outcome-independence test mismatches:", bad); assert bad == 0
    T = build_table(S)
    fc = pd.DataFrame({"family": sorted(S["family"].unique())}); fc["class"] = fc["family"].map(klass)
    fc["trades"] = fc["family"].map(S["family"].value_counts())
    assert (fc["class"] != "UNMAPPED").all(), fc[fc["class"] == "UNMAPPED"]
    T["class"] = T["family"].map(dict(zip(fc["family"], fc["class"])))
    T = T.sort_values(["pos", "side"], kind="stable").reset_index(drop=True)
    T.to_parquet(DEST / "trades.parquet"); fc.to_csv(DEST / "family_class.csv", index=False)
    fc.to_csv(REPORTS / "unified_family_class.csv", index=False)
    pd.set_option("display.width", 200); pd.set_option("display.max_rows", 80)
    print("trades:", len(T), "| multi-label:", int((T["nlab"] > 1).sum()))
    print(fc.groupby("class")["trades"].agg(["size", "sum"]).to_string())
    print(T.groupby([T["t"].dt.year >= 2024, "class"])["r_e0"].agg(["size", "mean"]).round(4).to_string())
    log_run("UNIFIED_STAGE0_TABLE", "finished", plan=sha[:12], version="v4", trades=int(len(T)), outcome_test=bad)


if __name__ == "__main__":
    main()
