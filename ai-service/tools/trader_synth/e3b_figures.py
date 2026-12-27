"""The numbers behind the step E3b figures (docs/trader/reporting.md; E3b brief, part C): the
candidate grids, the confusion matrices, the flag rates per archetype (v2 against v3), the
martingale chain on two hand-made histories and the v3 Layer A score per archetype. Every function
returns aggregates only (the hand-made examples are invented histories)."""

from datetime import datetime, timedelta

import pandas as pd

from app.trader.engine import Trade, normalise
from app.trader.engine.config import default_engine_config
from app.trader.engine.derive import derive
from app.trader.engine.detectors import run_detectors
from tools.trader_synth import e3a_figures as e3
from tools.trader_synth.calibrate_detectors import DETECTORS, PREREG_E3B_PATH, metrics
from tools.trader_synth.generator import load_toml

STEP = "E3b"
PREREG, PREREG_SHA = load_toml(PREREG_E3B_PATH)
ARCHETYPES = e3.ARCHETYPES
QUANTILES = (5, 25, 50, 75, 95)


def flagged(series: pd.Series) -> pd.Series:
    """A flag column as booleans: a detector that did not run (None / NaN) is not flagged."""
    return series.map(lambda v: bool(v) if v is not None and v == v else False)


# short names of the candidate parameters, for axis labels (E3c, presentation only)
SHORT = {
    "revenge_gap_minutes": ("g", ""),
    "revenge_risk_multiple": ("x", ""),
    "revenge_strength_scale": ("s", ""),
    "flag_min_episodes": ("e", ""),
    "martingale_volume_multiple": ("m", ""),
    "martingale_min_steps": ("s", ""),
    "martingale_min_episodes": ("E", ""),
    "martingale_min_escalation": ("r", ""),
    "grid_min_unprotected": ("u", ""),
    "grid_risk_multiple": ("x", ""),
    "grid_min_groups": ("G", ""),
    "burst_window_hours": ("", "h"),
    "burst_multiple": ("x", ""),
    "tilt_daily_loss": ("loss", ""),
    "tilt_after_hours": ("", "h"),
    "no_stop_min_share": ("q", ""),
    "stop_moved_strength_share": ("", ""),
}
# what each short name means, per detector (for legends and docs)
KEYS = {
    "revenge": "g = gap (min), x = risk multiple, s = strength scale, e = minimum episodes",
    "martingale": (
        "m = volume multiple, s = minimum steps, E = minimum episodes, r = minimum escalation rate"
    ),
    "grid": "u = minimum unprotected positions, x = risk multiple, G = minimum groups",
    "overtrading": "h = burst window (hours), x = burst multiple",
    "tilt": "loss = daily loss share, h = hours after (bursts: 2 h, x8 as chosen for overtrading)",
    "no_stop": "q = minimum share of trades without an initial stop",
    "stop_moved_away": "strength share (flag when the moved share >= half of it)",
}


def parse_label(label: str) -> dict[str, str]:
    """``"k=v, k=v"`` (the calibration's label) as a dict of strings, in order."""
    return dict(part.split("=", 1) for part in label.split(", "))


def short_label(detector: str, label: str) -> str:
    """A compact axis label for one candidate, e.g. "m2.0 s3 E1 r0.25". Tilt's burst values
    (fixed by the overtrading choice) are left out."""
    values = parse_label(label)
    if detector == "tilt":
        values = {k: v for k, v in values.items() if not k.startswith("burst_")}
    parts = []
    for key, value in values.items():
        before, after = SHORT[key]
        if key == "tilt_daily_loss":
            value = f"{float(value):.0%}"
            before = ""
        parts.append(f"{before}{value}{after}")
    return " ".join(parts)


def grid_rows(table: pd.DataFrame) -> list[dict]:
    """One row per candidate (training): its values, precision, recall, F1, FPR, flagged count
    and whether it was chosen. ``table``: the calibration's train_grid_metrics.csv. E3c added the
    ``short_label`` column (the axis label); every other column is as in E3b."""
    cols = ["detector", "candidate", "label", "precision", "recall", "f1", "fpr", "flagged",
            "tp", "fp", "fn", "tn", "chosen"]  # fmt: skip
    out = table[cols].copy()
    for c in ("precision", "recall", "f1", "fpr"):
        out[c] = out[c].round(4)
    out["short_label"] = [short_label(d, lab) for d, lab in zip(out.detector, out.label,
                                                                   strict=True)]  # fmt: skip
    return out.to_dict("records")


def candidate_groups(rows: list[dict], detector: str) -> list[dict]:
    """The candidates of one detector in runs of the fastest-varying parameter (the last one
    listed): first and last index, the fixed values, and the values of the last parameter. A
    compact, complete index -> values table for the docs."""
    own = [r for r in rows if r["detector"] == detector]
    keys = list(parse_label(own[0]["label"]))
    if detector == "tilt":
        keys = [k for k in keys if not k.startswith("burst_")]
    *fixed, last = keys
    groups: list[dict] = []
    for r in own:
        v = parse_label(r["label"])
        head = tuple(v[k] for k in fixed)
        if groups and groups[-1]["head"] == head:
            groups[-1]["last"].append(v[last])
            groups[-1]["to"] = r["candidate"]
        else:
            groups.append({"head": head, "from": r["candidate"], "to": r["candidate"],
                           "last": [v[last]]})  # fmt: skip
    return [{"detector": detector, "indexes": f"{g['from']}-{g['to']}",
             **dict(zip(fixed, g["head"], strict=True)), last: " / ".join(g["last"])}
            for g in groups]  # fmt: skip


def confusion_rows(truths: dict[str, pd.DataFrame], flags: dict[str, pd.DataFrame]) -> list[dict]:
    """Per detector and split: truth against the v3 flag (all traders of the split). ``truths``:
    split -> truth table (trader_id index, one bool column per detector); ``flags``: split -> the
    v3 evaluation (trader_id index, d_<name>_flag columns)."""
    rows = []
    for split in truths:
        t, f = truths[split], flags[split].loc[truths[split].index]
        for name in DETECTORS:
            m = metrics(t[name].to_numpy(), flagged(f[f"d_{name}_flag"]).to_numpy())
            rows.append({"detector": name, "split": split, "traders": len(t),
                         "prevalence": round(float(t[name].mean()), 4),
                         **{k: round(v, 4) if isinstance(v, float) else v
                            for k, v in m.items()}})  # fmt: skip
    return rows


def flag_rate_rows(traders: pd.DataFrame, v2: pd.DataFrame, v3: pd.DataFrame) -> list[dict]:
    """Flag rate (%) per detector and archetype, pure training traders: v2 provisional (as
    stored by the dataset build) and v3 calibrated."""
    pure = traders[(traders.kind == "pure") & (traders.split == "train")]
    v2i, v3i = v2.set_index("trader_id"), v3.set_index("trader_id")
    rows = []
    for a in ARCHETYPES:
        ids = pure.loc[pure["first"] == a, "trader_id"]
        for name in DETECTORS:
            for version, table in (("v2", v2i), ("v3", v3i)):
                rate = flagged(table.loc[ids, f"d_{name}_flag"]).mean() * 100
                rows.append({"archetype": a, "detector": name, "version": version,
                             "traders": len(ids),
                             "flag_rate_pct": round(float(rate), 1)})  # fmt: skip
    return rows


# --- the martingale chain on two hand-made histories --------------------------------------------

T0 = datetime(2026, 3, 2, 10, 0)


def _trade(i: int, minute: float, volume: float, net: float) -> Trade:
    opened = T0 + timedelta(minutes=minute)
    return Trade(trade_id=f"{i:03d}", side="buy", volume=volume, open_time=opened,
                 close_time=opened + timedelta(minutes=10), entry_price=2000.0,
                 exit_price=2000.0 + net / (100 * volume), initial_known=True, sl_initial=1990.0,
                 tp_initial=2020.0, sl_final=1990.0, tp_final=2020.0, commission=0.0, swap=0.0,
                 net_pnl=net)  # fmt: skip


def chain_examples() -> dict[str, list[Trade]]:
    """Two invented traders. Doubling: three streaks 0.5 -> 1 -> 2 lots lost, then 4 lots won,
    among 0.5-lot winners. Varying: the size goes up and down inside its losing streaks (an
    escalation is always followed by a smaller trade), with no chain."""
    doubling, k = [], 0
    for streak in range(3):
        for j, (v, net) in enumerate([(0.5, -10), (1.0, -20), (2.0, -40), (4.0, 80)]):
            doubling.append(_trade(k, 300 * streak + 20 * j, v, net))
            k += 1
    doubling += [_trade(k + n, 1000 + 300 * n, 0.5, 10) for n in range(20)]
    varying, k = [], 0
    for streak in range(4):
        for j, (v, net) in enumerate([(0.5, -10), (1.0, -10), (0.6, -10), (1.2, -10), (0.5, 10)]):
            varying.append(_trade(k, 300 * streak + 20 * j, v, net))
            k += 1
    varying += [_trade(k + n, 1500 + 300 * n, 0.5, 10) for n in range(15)]
    return {"doubling": doubling, "varying": varying}


def chain_rows(config=None) -> tuple[list[dict], dict[str, object]]:
    """Per trade of each example: volume, result, and whether the shipped v3 martingale named it
    in an episode; plus each example's detection."""
    config = config or default_engine_config()
    rows, results = [], {}
    for name, trades in chain_examples().items():
        h = normalise(trades, currency="USD", contract_size=100.0, starting_balance=10_000.0)
        result = run_detectors(derive(h), config.detectors, config.features)["martingale"]
        results[name] = result
        named = set(result.trade_ids)
        for n, t in enumerate(h.trades):
            rows.append({"example": name, "trade": n, "volume": t.volume, "net": t.net_pnl,
                         "in_episode": t.trade_id in named, "flag": result.flag,
                         "episodes": result.episodes})  # fmt: skip
    return rows, results


def layer_a_rows(traders: pd.DataFrame, v3: pd.DataFrame) -> list[dict]:
    """Per archetype (pure training): quantiles of the v3 Layer A total, the v2 total as stored,
    and how many traders hit each cap (applied, and binding: the total was above it)."""
    pure = traders[(traders.kind == "pure") & (traders.split == "train")]
    joined = pure.merge(v3, on="trader_id", suffixes=("", "_v3"))
    rows = []
    for a in ARCHETYPES:
        p = joined[joined["first"] == a]
        x = p.rule_total.dropna().astype(float)
        old = p.rule_score.dropna().astype(float)
        rows.append({"archetype": a, "traders": len(p), "scored": int(len(x)),
                     **{f"p{q}": round(float(x.quantile(q / 100)), 2) for q in QUANTILES},
                     "mean": round(float(x.mean()), 2),
                     "v2_median": round(float(old.median()), 2),
                     "cap_martingale": int(p.cap_martingale.sum()),
                     "cap_martingale_binding": int(p.cap_martingale_binding.sum()),
                     "cap_no_stop": int(p.cap_no_stop.sum()),
                     "cap_no_stop_binding": int(p.cap_no_stop_binding.sum())})  # fmt: skip
    return rows
