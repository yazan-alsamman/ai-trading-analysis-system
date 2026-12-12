"""Stage 0 (part 2): one row per trade from stage0_source_rows (eligible only), families as flags, family -> class (M2)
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


def main() -> None:
    sha = verify(PLAN)
    S = pd.read_parquet(DEST / "stage0_source_rows.parquet")
    S = S[S["eligible"]].copy()
    S["key"] = S.groupby(["pos", "side", np.round(S["r_src"], 9)], sort=False).ngroup()
    fams = S.groupby("key")["family"].agg(lambda s: tuple(sorted(set(s))))
    T = S.drop_duplicates("key").set_index("key").drop(columns=["family", "eligible"]).join(fams.rename("fams")).reset_index(drop=True)
    T["nlab"] = T["fams"].str.len(); T["family"] = T["fams"].str[0]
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
    log_run("UNIFIED_STAGE0_TABLE", "finished", plan=sha[:12], trades=int(len(T)))


if __name__ == "__main__":
    main()
