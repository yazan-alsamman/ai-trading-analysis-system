"""The checks and figures of step E3a2 (docs/trader/reporting.md; E3a2 brief parts C and E).

The E3a functions (``e3a_figures``) are reused for the figures both steps share; this module adds
the E3a2 checks: the shortcut check with sizing mode and session preference, regime balance before
and after quota selection, skill and edge, sizing modes, direction, costs, and P(good) with the
reference-spread and zero-swap sensitivities. Every function returns aggregates only.
"""

import numpy as np
import pandas as pd

from tools.trader_synth import e3a_figures as e3
from tools.trader_synth.generator import (
    GENERATOR_V12_PATH,
    PREREG_E3A2_PATH,
    SESSIONS,
    TRENDS,
    VOLS,
    load_toml,
)

STEP = "E3a2"
SPLITS = e3.SPLITS
PREREG, PREREG_SHA = load_toml(PREREG_E3A2_PATH)
GENERATOR, GENERATOR_SHA = load_toml(GENERATOR_V12_PATH)
ARCHETYPES = e3.ARCHETYPES
REGIMES = [f"{t}/{v}" for t in TRENDS for v in VOLS]
MODES = GENERATOR["sizing"]["modes"]


def load_candidates(folder) -> pd.DataFrame:
    return pd.concat(
        [pd.read_parquet(folder / f"{s}_candidates.parquet").assign(split=s) for s in SPLITS]
    ).reset_index(drop=True)


# --- C1: the shortcut check ---------------------------------------------------------------------


def nuisance_matrix(frame: pd.DataFrame, secondary: bool = False) -> pd.DataFrame:
    """Start year, account size, target length, regime, sizing mode and session preference
    (primary session and narrow window); secondary adds the actual length and the duration."""
    out = pd.DataFrame(index=frame.index)
    for y in range(2016, 2026):
        out[f"year_{y}"] = (frame.start_year == y).astype(float)
    out["log_account"] = np.log10(frame.account_size.astype(float))
    for t in PREREG["strata"]["history_targets"]:
        out[f"target_{t}"] = (frame.target == t).astype(float)
    for t in TRENDS:
        out[f"trend_{t}"] = (frame.trend == t).astype(float)
    for v in VOLS:
        out[f"vol_{v}"] = (frame.volatility == v).astype(float)
    for m in MODES:
        out[f"sizing_{m}"] = (frame.sizing == m).astype(float)
    for s in SESSIONS:
        out[f"session_{s}"] = (frame.primary_session == s).astype(float)
    out["session_narrow"] = frame.narrow_window.astype(float)
    if secondary:
        out["log_actual"] = np.log10(frame.actual.astype(float).clip(lower=1))
        out["log_days"] = np.log10(frame.history_days.astype(float).clip(lower=0.01))
    return out


def shortcut_check(
    traders: pd.DataFrame, secondary: bool = False, columns: list[str] | None = None
) -> dict:
    """Pre-registered: multinomial LR (default C = 1.0, max_iter 2000) on standardised nuisance
    variables; fit on training pure traders, macro F1 on validation pure traders."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import confusion_matrix, f1_score
    from sklearn.preprocessing import StandardScaler

    pure = traders[traders.kind == "pure"]
    train, valid = pure[pure.split == "train"], pure[pure.split == "validation"]
    xt, xv = nuisance_matrix(train, secondary), nuisance_matrix(valid, secondary)
    if columns is not None:
        keep = [c for c in xt.columns if any(c.startswith(p) for p in columns)]
        xt, xv = xt[keep], xv[keep]
    scaler = StandardScaler().fit(xt)
    model = LogisticRegression(max_iter=2000)
    model.fit(scaler.transform(xt), train["first"])
    pred = model.predict(scaler.transform(xv))
    return {
        "macro_f1": float(f1_score(valid["first"], pred, average="macro", labels=ARCHETYPES)),
        "chance": 1 / len(ARCHETYPES),
        "threshold": PREREG["shortcut_check"]["threshold"],
        "confusion": confusion_matrix(valid["first"], pred, labels=ARCHETYPES).tolist(),
    }


VARIABLES = (
    ("start year", ["year_"], False),
    ("account size", ["log_account"], False),
    ("target length", ["target_"], False),
    ("regime", ["trend_", "vol_"], False),
    ("sizing mode", ["sizing_"], False),
    ("session preference", ["session_"], False),
    ("actual length", ["log_actual"], True),
    ("duration (days)", ["log_days"], True),
)


def shortcut_by_variable(traders: pd.DataFrame) -> list[dict]:
    return [
        {"variables": name, "macro_f1": round(shortcut_check(traders, sec, pre)["macro_f1"], 4)}
        for name, pre, sec in VARIABLES
    ]


# --- B7: regime balance ---------------------------------------------------------------------------


def regime_balance_rows(candidates: pd.DataFrame) -> list[dict]:
    """Share of each realised regime among candidates (before) and kept traders (after), per split
    and kind; and, for kept pure traders, the spread of (target x regime) cell counts."""
    rows = []
    for split in SPLITS:
        for kind in ("pure", "blend"):
            part = candidates[(candidates.split == split) & (candidates.kind == kind)]
            for stage, frame in (("before", part), ("after", part[part.selected])):
                n = len(frame)
                for reg in [*REGIMES, "none"]:
                    rows.append({
                        "split": split, "kind": kind, "stage": stage, "regime": reg,
                        "traders": int((frame.regime == reg).sum()),
                        "share": round(float((frame.regime == reg).mean()), 4) if n else None,
                    })  # fmt: skip
    return rows


def cell_balance_rows(candidates: pd.DataFrame) -> list[dict]:
    """Kept pure traders per archetype x target x regime: min / max per cell and empty cells."""
    rows = []
    kept = candidates[candidates.selected & (candidates.kind == "pure")]
    for split in SPLITS:
        part = kept[kept.split == split]
        for a in ARCHETYPES:
            p = part[part.group == a]
            counts = p.groupby(["target", "regime"]).size()
            cells = [(t, r) for t in PREREG["strata"]["history_targets"] for r in REGIMES]
            n = np.array([int(counts.get(c, 0)) for c in cells])
            years = p.year.value_counts()
            rows.append({
                "split": split, "archetype": a, "traders": len(p), "cells": len(cells),
                "empty": int((n == 0).sum()), "min": int(n.min()), "max": int(n.max()),
                "ideal": round(len(p) / len(cells), 2),
                "years": int(len(years)),
                "year_min": int(years.min()), "year_max": int(years.max()),
            })  # fmt: skip
    return rows


# --- B1: skill and edge ---------------------------------------------------------------------------


def skill_edge_rows(
    traders: pd.DataFrame, features: pd.DataFrame, generator: dict | None = None
) -> list[dict]:
    """Per archetype: the skill drawn and the history expectancy against the Edge range of the
    given generator (default v1.2; E3a3 passes v1.3, whose novice centre differs)."""
    gen = generator if generator is not None else GENERATOR
    joined = traders.merge(features[["trader_id", "f_expectancy_r"]], on="trader_id")
    pure = joined[(joined.kind == "pure") & (joined.split == "train")]
    rows = []
    for a in ARCHETYPES:
        p = pure[pure["first"] == a]
        e = p.f_expectancy_r.dropna().astype(float)
        lo, hi = gen["skill"]["edge_target_r"][a]
        rows.append({
            "archetype": a, "traders": len(p), "skill_centre": gen["skill"]["centre"][a],
            "skill_p5": round(float(p.skill.quantile(0.05)), 3),
            "skill_median": round(float(p.skill.median()), 3),
            "skill_p95": round(float(p.skill.quantile(0.95)), 3),
            "skill_at_zero": round(float((p.skill == 0).mean()), 4),
            "edge_target_low": lo, "edge_target_high": hi,
            "expectancy_measured": int(len(e)),
            "expectancy_p25": round(float(e.quantile(0.25)), 4),
            "expectancy_median": round(float(e.median()), 4),
            "expectancy_p75": round(float(e.quantile(0.75)), 4),
            "positive_share": round(float((e > 0).mean()), 4),
            "flag_below_10pct": bool((e > 0).mean() < PREREG["edge"]["flag_below"]),
        })  # fmt: skip
    return rows


# --- B2: sizing -----------------------------------------------------------------------------------


def sizing_rows(traders: pd.DataFrame, features: pd.DataFrame) -> list[dict]:
    joined = traders.merge(features[["trader_id", "f_risk_cv"]], on="trader_id")
    pure = joined[(joined.kind == "pure") & (joined.split == "train")]
    rows = []
    for a in ARCHETYPES:
        p = pure[pure["first"] == a]
        rows.append({"table": "share", "archetype": a, **{
            m: round(float((p.sizing == m).mean()), 4) for m in MODES}})  # fmt: skip
    train = joined[joined.split == "train"]
    for m in MODES:
        x = train.loc[train.sizing == m, "f_risk_cv"].dropna().astype(float)
        rows.append({
            "table": "risk_cv", "sizing": m, "traders": int(len(x)),
            **{f"p{q}": round(float(x.quantile(q / 100)), 4) for q in (1, 5, 25, 50, 75, 95, 99)},
        })  # fmt: skip
    return rows


# --- B5: direction --------------------------------------------------------------------------------


def direction_rows(traders: pd.DataFrame) -> list[dict]:
    """Per archetype (training, pure): mean long share of trades, the long and short P&L, and
    P(good) for mostly-long (> 60% long), balanced and mostly-short (< 40%) traders."""
    pure = traders[(traders.kind == "pure") & (traders.split == "train")]
    rows = []
    for a in [*ARCHETYPES, "all"]:
        p = pure if a == "all" else pure[pure["first"] == a]
        side = pd.cut(p.long_share, [-0.01, 0.4, 0.6, 1.01], labels=["short", "balanced", "long"])
        gross = p.pnl_long.abs().sum() + p.pnl_short.abs().sum()
        row = {
            "archetype": a, "traders": len(p),
            "long_share_mean": round(float(p.long_share.mean()), 4),
            "pnl_long_share": round(float(p.pnl_long.abs().sum() / gross), 4) if gross else None,
            "pnl_long_total_per_trader": round(float(p.pnl_long.mean()), 2),
            "pnl_short_total_per_trader": round(float(p.pnl_short.mean()), 2),
        }  # fmt: skip
        for k in ("long", "balanced", "short"):
            g = p[side == k]
            row[f"traders_{k}"] = len(g)
            row[f"p_good_{k}"] = round(float(g.good.mean()), 4) if len(g) else None
        rows.append(row)
    return rows


# --- costs ----------------------------------------------------------------------------------------


def cost_rows(traders: pd.DataFrame) -> list[dict]:
    """Per archetype (training, pure): spread, commission and swap summed over traders, each as a
    share of the summed absolute gross P&L before costs (gross = net + the three costs)."""
    pure = traders[(traders.kind == "pure") & (traders.split == "train")]
    rows = []
    for a in [*ARCHETYPES, "all"]:
        p = pure if a == "all" else pure[pure["first"] == a]
        gross = p.net_pnl + p.cost_spread + p.cost_commission + p.cost_swap
        base = float(gross.abs().sum())
        rows.append({
            "archetype": a, "traders": len(p),
            "spread_share": round(float(p.cost_spread.sum()) / base, 4),
            "commission_share": round(float(p.cost_commission.sum()) / base, 4),
            "swap_share": round(float(p.cost_swap.sum()) / base, 4),  # negative: swap earned
            "net_over_gross": round(float(p.net_pnl.sum()) / base, 4),
        })  # fmt: skip
    return rows


# --- C2: P(good) --------------------------------------------------------------------------------


def _pg(p: pd.DataFrame) -> dict:
    return {
        "traders": len(p),
        "p_good": round(float(p.good.mean()), 4),
        "p_good_reference_spread": round(float(p.good_reference_spread.mean()), 4),
        "p_good_zero_swap": round(float(p.good_zero_swap.mean()), 4),
        "blown_share": round(float((p.blown_in_history | p.blown_in_future).mean()), 4),
    }


def p_good_rows(traders: pd.DataFrame) -> list[dict]:
    rows = []
    for split in SPLITS:
        part = traders[traders.split == split]
        for a in ARCHETYPES:
            p = part[(part.kind == "pure") & (part["first"] == a)]
            rows.append({"split": split, "group": a, **_pg(p)})
        for kind in ("pure", "blend"):
            rows.append({"split": split, "group": f"all {kind}", **_pg(part[part.kind == kind])})
        rows.append({"split": split, "group": "all", **_pg(part)})
    return rows


def p_good_year_rows(traders: pd.DataFrame) -> list[dict]:
    """P(good) of training traders (pure and blended) by the history's start year."""
    train = traders[traders.split == "train"]
    rows = []
    for y in sorted(train.start_year.unique()):
        rows.append({"year": int(y), **_pg(train[train.start_year == y])})
    return rows
