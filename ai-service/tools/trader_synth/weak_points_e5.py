"""FROZEN copy of step E5's weak-point rules (preregistration E5-weak-points-v1), kept so the E5
evaluation stays reproducible after step E5c replaced the run-time rules in weak_points.py.
Not used at run time.

Weak points and what-if (preregistration E5-weak-points-v1). They NEVER change the score, the
type, the band or the grade: this module only reads an Evaluation and the Layer A result.

    money weak points   segments of the trader's own closed trades (session, 4-hour block,
                        weekday, direction, after a loss, around news, holding time, volume,
                        the day after a big loss, held through the weekend, no initial stop)
                        whose net P&L per trade is below the rest's: a permutation test (2,000
                        permutations, fixed seeds), Benjamini-Hochberg at q = 0.10 across the
                        trader's eligible segments, and a stability rule (below the rest in both
                        halves of the history); and flagged detectors (tilt never alone), merged
                        when their trades overlap by half or more. Ranked by money impact =
                        (segment mean - rest mean) x segment trades; at most 5.
    Layer A weak points the scored features with the most points lost (at most 3, at least 5
                        points), skipping those a reported money weak point already covers.
    what-if             a hindsight estimate: the final balance and maximum drawdown without a
                        losing weak point's trades, and for the volume weak point with every
                        volume capped at the median. No price simulation, no new trades.

Stateless and deterministic: the same history gives the same weak points.
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from statistics import median

import numpy as np

from app.trader.engine.derive import derive
from app.trader.engine.features import (
    Inputs,
    Sequence,
    held_over_weekend,
    max_drawdown,
    session_of,
)
from app.trader.engine.history import History, Trade
from app.trader.style_change import split_counts

# --- the fixed numbers (preregistration E5-weak-points-v1) ----------------------------------------
SESSIONS = ("asia", "london", "london_new_york_overlap", "new_york", "late")
HOUR_EDGES = (0, 4, 8, 12, 16, 20, 24)
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOLD_EDGES = (15.0, 1440.0)
AFTER_LOSS_MINUTES = 15
NEWS_WINDOW_MINUTES = 15
BIG_LOSS_PERCENTILE = 90
MIN_SEGMENT_TRADES = 10
MIN_SEGMENT_SHARE = 0.05
MIN_REST_TRADES = 10
MIN_HISTORY_SEGMENTS = 30
MIN_HISTORY = 10
PERMUTATIONS = 2000
CONFIG_SEED = 20261225
BH_Q = 0.10
MIN_HALF_TRADES = 5
MAX_MONEY = 5
MAX_RULE = 3
MIN_POINTS_LOST = 5.0
MERGE_AT = 0.5
DETECTORS = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
TILT_PARTNERS = ("revenge", "martingale", "overtrading")
TOO_FEW_TRADES = "too_few_trades"
NOT_STABLE = "not_stable"
HINDSIGHT_NOTE = (
    "What-if figures are a hindsight estimate: the trades were chosen after the fact, so removing "
    "them overstates the gain. No prices were simulated and no new trades were added."
)
MAPPING = {
    "no_sl_rate": ("segment:no_initial_stop", "detector:no_stop"),
    "weekend_hold_rate": ("segment:friday_close",),
    "news_entry_rate": ("segment:news_15m",),
    "size_after_loss": ("detector:martingale",),
    "martingale_index": ("detector:martingale",),
    "tilt_score": ("detector:tilt",),
    "pnl_after_loss": ("segment:after_loss_15m", "detector:revenge"),
    "reentry_gap_after_loss": ("segment:after_loss_15m", "detector:revenge"),
    "same_side_reentry": ("segment:after_loss_15m", "detector:revenge"),
    "trades_per_day_cv": ("detector:overtrading",),
    "loss_beyond_sl_rate": ("detector:stop_moved_away",),
    "risk_cv": ("segment:volume:above_median",),
}
SESSION_TITLES = {"asia": "the Asia session", "london": "the London session",
                  "london_new_york_overlap": "the London / New York overlap",
                  "new_york": "the New York session", "late": "the late session"}  # fmt: skip


# --- segments ---


@dataclass(frozen=True)
class Segment:
    id: str
    title: str
    members: np.ndarray  # bool, by trade index
    defined: np.ndarray  # bool: trades the segment and its rest are drawn from


def _hold_bucket(minutes: float) -> str:
    if minutes < HOLD_EDGES[0]:
        return "scalper"
    return "intraday" if minutes < HOLD_EDGES[1] else "swing"


def segments(history: History, settings: dict, calendar=None) -> list[Segment]:
    """Every candidate segment of A1 (before eligibility), in a fixed order."""
    trades = history.trades
    n = len(trades)
    every = np.ones(n, dtype=bool)
    out: list[Segment] = []

    def add(sid, title, members, defined=every):
        out.append(Segment(sid, title, np.asarray(members, dtype=bool),
                           np.asarray(defined, dtype=bool)))  # fmt: skip

    timed = np.array([t.open_utc is not None for t in trades], dtype=bool)
    sessions = [session_of(t.open_utc, settings["sessions"]) if t.open_utc is not None else None
                for t in trades]  # fmt: skip
    for name in SESSIONS:
        add(f"session:{name}", f"Trades in {SESSION_TITLES[name]}",
            [s == name for s in sessions], timed)  # fmt: skip
    for a, b in zip(HOUR_EDGES, HOUR_EDGES[1:], strict=False):
        add(f"hour_block:{a:02d}-{b:02d}", f"Trades entered {a:02d}:00-{b:02d}:00",
            [a <= t.open_time.hour < b for t in trades])  # fmt: skip
    for k, day in enumerate(WEEKDAYS):
        add(f"weekday:{day}", f"Trades entered on {day.capitalize()}",
            [t.open_time.weekday() == k for t in trades])  # fmt: skip
    add("direction:long", "Long trades", [t.side == "buy" for t in trades])
    add("direction:short", "Short trades", [t.side == "sell" for t in trades])

    seq = Sequence(trades)
    after = []
    for j, t in enumerate(trades):
        i = seq.previous_close(j)
        after.append(i is not None and trades[i].net_pnl < 0
                     and (t.open_time - trades[i].close_time).total_seconds()
                     <= AFTER_LOSS_MINUTES * 60)  # fmt: skip
    add("after_loss_15m", "Trades entered within 15 minutes after a loss", after)

    if calendar is not None:
        series = set(settings["news_series"])
        covered = [t.open_utc is not None and calendar.covers(t.open_utc) for t in trades]
        near = [c and any(e.code in series for e in calendar.near(
                    t.open_utc, NEWS_WINDOW_MINUTES, importance=settings["news_importance"]))
                for t, c in zip(trades, covered, strict=True)]  # fmt: skip
        add("news_15m", "Trades entered within 15 minutes of high-impact news", near, covered)

    buckets = [_hold_bucket(t.hold_minutes) for t in trades]
    for name, title in (("scalper", "under 15 minutes"), ("intraday", "15 minutes to a day"),
                        ("swing", "a day or longer")):  # fmt: skip
        add(f"hold:{name}", f"Trades held {title}", [b == name for b in buckets])

    if n:
        mid = median(t.volume for t in trades)
        above = [t.volume > mid for t in trades]
        add("volume:above_median", "Trades larger than your usual size", above)
        add("volume:at_or_below_median", "Trades at or below your usual size",
            [not a for a in above])  # fmt: skip

    add("day_after_big_loss", "Trades on the day after a big losing day", _day_after(trades))
    hour = settings["weekend_probe_hour"]
    add("friday_close", "Trades held through the weekend",
        [held_over_weekend(t, hour) for t in trades])  # fmt: skip
    known = [t.stop_at_entry is not None for t in trades]
    add("no_initial_stop", "Trades opened without a stop",
        [t.stop_at_entry is False for t in trades], known)  # fmt: skip
    return out


def _day_after(trades: tuple[Trade, ...]) -> list[bool]:
    daily: dict = defaultdict(float)
    for t in trades:
        daily[t.close_time.date()] += t.net_pnl
    losses = [-v for v in daily.values() if v < 0]
    if not losses:
        return [False] * len(trades)
    threshold = float(np.percentile(losses, BIG_LOSS_PERCENTILE))
    big = sorted(d for d, v in daily.items() if v < 0 and -v > threshold)
    entry_days = sorted({t.open_time.date() for t in trades})
    targets = set()
    for d in big:
        later = [e for e in entry_days if e > d]
        if later:
            targets.add(later[0])
    return [t.open_time.date() in targets for t in trades]


# --- the test ---


def segment_seed(segment_id: str, config_seed: int = CONFIG_SEED) -> int:
    digest = hashlib.sha256(f"{config_seed}:{segment_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def permutation_p(values: np.ndarray, members: np.ndarray, seed: int,
                  permutations: int = PERMUTATIONS) -> float:  # fmt: skip
    """Two-sided permutation p-value of (segment mean - rest mean)."""
    m, k = len(values), int(members.sum())
    observed = values[members].mean() - values[~members].mean()
    rng = np.random.default_rng(seed)
    picks = np.argpartition(rng.random((permutations, m)), k - 1, axis=1)[:, :k]
    sums = values[picks].sum(axis=1)
    total = values.sum()
    diffs = sums / k - (total - sums) / (m - k)
    extreme = int(np.sum(np.abs(diffs) >= abs(observed) - 1e-12))
    return (1 + extreme) / (permutations + 1)


def benjamini_hochberg(p_values: list[float], q: float = BH_Q) -> tuple[list[bool], list[float]]:
    """(rejected, adjusted p) in the input order."""
    m = len(p_values)
    if m == 0:
        return [], []
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, p_values[i] * m / rank)
        adjusted[i] = running
    cut = 0
    for rank, i in enumerate(order, 1):
        if p_values[i] <= rank * q / m:
            cut = rank
    rejected = [False] * m
    for i in order[:cut]:
        rejected[i] = True
    return rejected, adjusted


@dataclass
class SegmentResult:
    id: str
    title: str
    trades: int
    rest_trades: int
    mean: float
    rest_mean: float
    p_value: float
    p_adjusted: float | None = None
    bh: bool = False
    stable: bool | None = None
    status: str = "tested"  # tested / candidate / kept / not_stable
    trade_ids: tuple[str, ...] = ()
    net_pnl: float = 0.0

    @property
    def below(self) -> bool:
        return self.mean < self.rest_mean

    @property
    def impact(self) -> float:
        return (self.mean - self.rest_mean) * self.trades


def eligible(seg: Segment, n: int) -> bool:
    k = int(seg.members.sum())
    rest = int((seg.defined & ~seg.members).sum())
    return k >= MIN_SEGMENT_TRADES and k >= MIN_SEGMENT_SHARE * n and rest >= MIN_REST_TRADES


def stable(seg: Segment, pnl: np.ndarray) -> bool:
    n = len(pnl)
    early, _ = split_counts(n)
    for part in (slice(0, early), slice(early, n)):
        members, defined = seg.members[part], seg.defined[part]
        rest = defined & ~members
        if members.sum() < MIN_HALF_TRADES or rest.sum() < MIN_HALF_TRADES:
            return False
        if not pnl[part][members].mean() < pnl[part][rest].mean():
            return False
    return True


def test_segments(history: History, settings: dict, calendar=None) -> list[SegmentResult]:
    """A2-A4 on every eligible segment: p-values, BH, stability."""
    trades = history.trades
    n = len(trades)
    pnl = np.array([t.net_pnl for t in trades], dtype=float)
    ids = [t.trade_id for t in trades]
    results, segs = [], []
    for seg in segments(history, settings, calendar):
        if not eligible(seg, n):
            continue
        values, members = pnl[seg.defined], seg.members[seg.defined]
        rest = seg.defined & ~seg.members
        p = permutation_p(values, members, segment_seed(seg.id))
        results.append(SegmentResult(
            seg.id, seg.title, int(seg.members.sum()), int(rest.sum()),
            float(pnl[seg.members].mean()), float(pnl[rest].mean()), p,
            trade_ids=tuple(i for i, m in zip(ids, seg.members, strict=True) if m),
            net_pnl=float(pnl[seg.members].sum())))  # fmt: skip
        segs.append(seg)
    rejected, adjusted = benjamini_hochberg([r.p_value for r in results])
    for r, seg, rej, adj in zip(results, segs, rejected, adjusted, strict=True):
        r.p_adjusted, r.bh = adj, rej
        if rej and r.below:
            r.stable = stable(seg, pnl)
            r.status = "kept" if r.stable else NOT_STABLE
    return results


# --- detector weak points ---


def overlap(a, b) -> float:
    a, b = set(a), set(b)
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def detector_groups(detectors: dict) -> list[list[str]]:
    """Flagged detectors (tilt only beside a partner it overlaps), joined at overlap >= 0.5."""
    flagged = [d for d in DETECTORS if detectors.get(d) is not None and detectors[d].flag]
    ids = {d: detectors[d].trade_ids for d in flagged}
    if "tilt" in flagged and not any(
        p in flagged and overlap(ids["tilt"], ids[p]) >= MERGE_AT for p in TILT_PARTNERS
    ):
        flagged.remove("tilt")
    parent = {d: d for d in flagged}

    def root(d):
        while parent[d] != d:
            d = parent[d]
        return d

    for i, a in enumerate(flagged):
        for b in flagged[i + 1 :]:
            if overlap(ids[a], ids[b]) >= MERGE_AT:
                parent[root(b)] = root(a)
    groups: dict = defaultdict(list)
    for d in flagged:
        groups[root(d)].append(d)
    return [sorted(g, key=DETECTORS.index) for g in groups.values()]


def _impact(history: History, chosen: set) -> tuple[float | None, float, int, float | None, float]:
    """(impact, net of the chosen trades, count, chosen mean, rest mean)."""
    pnl = [(t.net_pnl, t.trade_id in chosen) for t in history.trades]
    inside = [p for p, c in pnl if c]
    outside = [p for p, c in pnl if not c]
    if not inside or not outside:
        return None, float(sum(inside)), len(inside), None, None
    a, b = sum(inside) / len(inside), sum(outside) / len(outside)
    return (a - b) * len(inside), float(sum(inside)), len(inside), a, b


# --- what-if --------------------------------------------------------------------------------------


def balance_summary(history: History, settings: dict) -> tuple[float | None, float | None]:
    """(final balance, maximum drawdown) with the engine's definitions."""
    if history.starting_balance is None:
        return None, None
    final = (history.starting_balance + sum(f.amount for f in history.cash_flows)
             + sum(t.net_pnl for t in history.trades))  # fmt: skip
    dd = max_drawdown(Inputs(derive(history, {}, settings), settings)).value
    return final, dd


def without(history: History, drop: set) -> History:
    kept = tuple(t for t in history.trades if t.trade_id not in drop)
    return replace(history, trades=kept)


def capped(
    history: History, lot_step: float = 0.01, min_lot: float = 0.01
) -> tuple[History, float]:
    cap = max(min_lot, math.floor(median(t.volume for t in history.trades) / lot_step + 1e-9)
              * lot_step)  # fmt: skip
    cap = round(cap, 2)
    trades = []
    for t in history.trades:
        if t.volume > cap:
            r = cap / t.volume
            t = replace(t, volume=cap, net_pnl=t.net_pnl * r, commission=t.commission * r,
                        swap=t.swap * r)  # fmt: skip
        trades.append(t)
    return replace(history, trades=tuple(trades)), cap


def _summary(before, after, digits=2) -> dict:
    def r(v, d):
        return None if v is None else round(v, d)

    return {
        "final_balance_before": r(before[0], digits),
        "final_balance_after": r(after[0], digits),
        "max_drawdown_before": r(before[1], 4),
        "max_drawdown_after": r(after[1], 4),
    }


def what_if(history: History, settings: dict, ids: set, volume: bool, base) -> dict:
    out = {"hindsight_estimate": True, "skip": None, "skip_reason": None, "size_cap": None}
    if history.starting_balance is None:
        out["skip_reason"] = "no_balance"
        return out
    net = sum(t.net_pnl for t in history.trades if t.trade_id in ids)
    if net < 0:
        out["skip"] = _summary(base, balance_summary(without(history, ids), settings))
    else:
        out["skip_reason"] = "trades_profitable"
    if volume:
        h, cap = capped(history)
        out["size_cap"] = {**_summary(base, balance_summary(h, settings)), "cap_volume": cap,
                           "approximation": True}  # fmt: skip
    return out


# --- the section ---


@dataclass
class Analysis:
    status: str
    reason: str | None
    segments_status: str
    segments_reason: str | None
    tested: list[SegmentResult] = field(default_factory=list)
    money: list[dict] = field(default_factory=list)  # every money weak point, ranked
    rule: list[dict] = field(default_factory=list)


def analyse(evaluation, rule_result, config, statuses: dict) -> Analysis:
    history = evaluation.history
    n = len(history.trades)
    settings = config.features
    if n < MIN_HISTORY:
        return Analysis("not_assessed", TOO_FEW_TRADES, "not_tested", TOO_FEW_TRADES)
    tested: list[SegmentResult] = []
    seg_status, seg_reason = "not_tested", TOO_FEW_TRADES
    if n >= MIN_HISTORY_SEGMENTS:
        tested = test_segments(history, settings, evaluation.calendar)
        seg_status, seg_reason = "tested", None
    start = history.starting_balance
    base = balance_summary(history, settings)

    weak: list[dict] = []
    for group in detector_groups(evaluation.detectors):
        chosen = set().union(*(evaluation.detectors[d].trade_ids for d in group))
        impact, net, count, mean, rest = _impact(history, chosen)
        title = ("emotional burst after losses" if {"revenge", "tilt"} & set(group)
                 else " + ".join(group))  # fmt: skip
        weak.append(
            {
                "id": "detector:" + "+".join(group),
                "kind": "detector",
                "title": title,
                "detectors": group,
                "segments": [],
                "trade_ids": sorted(chosen),
                "trades": count,
                "mean": mean,
                "rest_mean": rest,
                "impact": impact,
                "net_pnl": net,
                "validation_status": [
                    {"detector": d, "status": statuses[d][0], "caveat": statuses[d][1]}
                    for d in group
                ],
            }
        )
    for seg in (s for s in tested if s.status == "kept"):
        best, best_ov = None, 0.0
        for w in (w for w in weak if w["kind"] == "detector"):
            ov = overlap(seg.trade_ids, w["trade_ids"])
            if ov >= MERGE_AT and ov > best_ov:
                best, best_ov = w, ov
        stats = {"segment": seg.id, "title": seg.title, "trades": seg.trades,
                 "rest_trades": seg.rest_trades, "mean": seg.mean, "rest_mean": seg.rest_mean,
                 "p_value": seg.p_value, "p_adjusted": seg.p_adjusted, "impact": seg.impact,
                 "net_pnl": seg.net_pnl}  # fmt: skip
        if best is not None:
            best["segments"].append({**stats, "overlap": best_ov})
            continue
        weak.append(
            {
                "id": f"segment:{seg.id}",
                "kind": "segment",
                "title": seg.title,
                "detectors": [],
                "segments": [stats],
                "trade_ids": list(seg.trade_ids),
                "trades": seg.trades,
                "mean": seg.mean,
                "rest_mean": seg.rest_mean,
                "impact": seg.impact,
                "net_pnl": seg.net_pnl,
                "validation_status": [],
            }
        )
    weak.sort(key=lambda w: (w["impact"] is None, w["impact"] or 0.0, w["id"]))
    for w in weak:
        w["impact_share_of_start"] = (None if w["impact"] is None or not start
                                      else w["impact"] / start)  # fmt: skip
        volume = any(s["segment"] == "volume:above_median" for s in w["segments"])
        w["what_if"] = what_if(history, settings, set(w["trade_ids"]), volume, base)

    reported = weak[:MAX_MONEY]
    covered = set()
    for w in reported:
        covered |= {f"detector:{d}" for d in w["detectors"]}
        covered |= {f"segment:{s['segment']}" for s in w["segments"]}
    rule = []
    if rule_result is not None and rule_result.points_lost:
        specs = config.score["features"]
        for item in rule_result.points_lost:
            name = item["feature"]
            if name.startswith("cap:") or item["points_lost"] < MIN_POINTS_LOST:
                continue
            if covered & set(MAPPING.get(name, ())):
                continue
            rule.append({"feature": name, "value": evaluation.features[name].value,
                         "anchors": specs[name]["anchors"], "points": item["points"],
                         "points_lost": item["points_lost"]})  # fmt: skip
            if len(rule) == MAX_RULE:
                break
    return Analysis("assessed", None, seg_status, seg_reason, tested, weak, rule)


def _round(v, d=2):
    return None if v is None else round(float(v), d)


def section(analysis: Analysis) -> dict:
    """The report's weak_points field."""
    tested = analysis.tested
    funnel = {
        "eligible": len(tested),
        "below_rest": sum(s.below for s in tested),
        "significant_after_bh": sum(s.bh and s.below for s in tested),
        "kept": sum(s.status == "kept" for s in tested),
        "dropped_not_stable": sorted(s.id for s in tested if s.status == NOT_STABLE),
    }
    money = []
    for w in analysis.money[:MAX_MONEY]:
        money.append({
            "id": w["id"], "kind": w["kind"], "title": w["title"], "detectors": w["detectors"],
            "evidence": {
                "trades": w["trades"], "trade_ids": w["trade_ids"],
                "mean_net_pnl": _round(w["mean"]), "rest_mean_net_pnl": _round(w["rest_mean"]),
                "impact": _round(w["impact"]),
                "impact_share_of_start": _round(w["impact_share_of_start"], 4),
                "net_pnl": _round(w["net_pnl"]),
                "segments": [{"segment": s["segment"], "title": s["title"], "trades": s["trades"],
                              "rest_trades": s["rest_trades"], "mean_net_pnl": _round(s["mean"]),
                              "rest_mean_net_pnl": _round(s["rest_mean"]),
                              "p_value": _round(s["p_value"], 4),
                              "p_adjusted": _round(s["p_adjusted"], 4),
                              "impact": _round(s["impact"]), "net_pnl": _round(s["net_pnl"])}
                             for s in w["segments"]],
            },
            "validation_status": w["validation_status"],
            "what_if": w["what_if"],
        })  # fmt: skip
    rule = [{"feature": r["feature"], "value": r["value"] if isinstance(r["value"], str)
             else _round(r["value"], 4), "anchors": r["anchors"],
             "points_lost": _round(r["points_lost"])} for r in analysis.rule]  # fmt: skip
    return {
        "status": analysis.status,
        "reason": analysis.reason,
        "segments": {
            "status": analysis.segments_status,
            "reason": analysis.segments_reason,
            **funnel,
        },
        "money": money,
        "not_shown": max(0, len(analysis.money) - MAX_MONEY),
        "rule_score": rule,
        "note": HINDSIGHT_NOTE,
    }


def weak_points(evaluation, rule_result, config, statuses: dict) -> dict:
    return section(analyse(evaluation, rule_result, config, statuses))
