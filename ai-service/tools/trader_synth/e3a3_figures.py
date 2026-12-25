"""The checks and figures step E3a3 adds to E3a2's (docs/trader/reporting.md; E3a3 brief):
skill_vs_random per archetype against the random baseline, and the realised history expectancy
per archetype, E3a2 against E3a3. Every function returns aggregates only."""

import pandas as pd

from tools.trader_synth import e3a_figures as e3
from tools.trader_synth.generator import GENERATOR_V13_PATH, PREREG_E3A3_PATH, load_toml

STEP = "E3a3"
PREREG, PREREG_SHA = load_toml(PREREG_E3A3_PATH)
GENERATOR, GENERATOR_SHA = load_toml(GENERATOR_V13_PATH)
ARCHETYPES = e3.ARCHETYPES
QUANTILES = (5, 25, 50, 75, 95)


def _pure_train(traders: pd.DataFrame, features: pd.DataFrame, column: str) -> pd.DataFrame:
    joined = traders.merge(features[["trader_id", column]], on="trader_id")
    return joined[(joined.kind == "pure") & (joined.split == "train")]


def skill_vs_random_rows(traders: pd.DataFrame, features: pd.DataFrame, dataset: str) -> list[dict]:
    """Per archetype (training, pure): quantiles of skill_vs_random (the percentile of the net
    result among direction-flipped copies) and the share below the random baseline's 5th
    percentile (skill_vs_random < 0.05, pre-registered)."""
    below = PREREG["skill_vs_random"]["report_below"]
    pure = _pure_train(traders, features, "f_skill_vs_random")
    rows = []
    for a in ARCHETYPES:
        p = pure[pure["first"] == a]
        x = p.f_skill_vs_random.dropna().astype(float)
        rows.append({
            "dataset": dataset, "archetype": a, "traders": len(p), "measured": int(len(x)),
            **{f"p{q}": round(float(x.quantile(q / 100)), 4) if len(x) else None
               for q in QUANTILES},
            "below_5th_percentile_share": round(float((x < below).mean()), 4) if len(x) else None,
            "above_95th_percentile_share": round(float((x > 1 - below).mean()), 4)
            if len(x) else None,
        })  # fmt: skip
    return rows


def expectancy_rows(
    traders: pd.DataFrame, features: pd.DataFrame, dataset: str, generator: dict
) -> list[dict]:
    """Per archetype (training, pure): history expectancy (engine R) quantiles, the positive
    share and the generator's Edge range."""
    flag = PREREG["edge"]["flag_below"]
    pure = _pure_train(traders, features, "f_expectancy_r")
    rows = []
    for a in ARCHETYPES:
        p = pure[pure["first"] == a]
        x = p.f_expectancy_r.dropna().astype(float)
        lo, hi = generator["skill"]["edge_target_r"][a]
        positive = float((x > 0).mean())
        rows.append({
            "dataset": dataset, "archetype": a, "measured": int(len(x)),
            "skill_centre": generator["skill"]["centre"][a],
            **{f"p{q}": round(float(x.quantile(q / 100)), 4) for q in QUANTILES},
            "edge_target_low": lo, "edge_target_high": hi,
            "median_in_edge_range": bool(lo <= x.median() <= hi),
            "positive_share": round(positive, 4), "flag_below_10pct": bool(positive < flag),
        })  # fmt: skip
    return rows
