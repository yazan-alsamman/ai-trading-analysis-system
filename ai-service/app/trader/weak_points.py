"""Weak points, Layer B contributions and what-if (preregistration E5c-weak-points-v2, aligned
with decision 78, Component 3 and the guide's sections 9 and 11). They NEVER change the score,
the type, the band, the grade or the style change: this module only reads an Evaluation, the
Layer A result and the served Layer B model.

    segments        the decided splits (session, after a loss, with / without initial stop, news,
                    trend aligned / counter, holding time, direction, weekday) plus documented
                    additions (volume, the day after a large daily loss, weekend hold); each with
                    >= 15 trades with R and a rest of >= 10; mean R vs the rest by a two-sided
                    bootstrap (2,000 resamples, fixed seeds), Benjamini-Hochberg at q = 0.05,
                    lower than the rest, stable in both halves
    money           one definition for segments and detectors: the own net total of the weak
                    point's trades; reported only at <= -1% of the starting balance
    order           behavioural tier first, then calendar (session, weekday), then model
                    explanations; most money lost first; at most 5 in total
    model           exact Layer B contributions (coefficient x standardised value, log-odds),
                    grouped per feature; a group at <= -0.25 fills a free slot
    what_if         the two decided replays: fixed 1% risk, and no trade within 30 minutes after a
                    loss (estimates: other trades assumed unchanged)

Stateless and deterministic: the same history gives the same output.
"""

from __future__ import annotations

import fnmatch
import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import timedelta
from statistics import median

import numpy as np

from app.trader.classifier import CATEGORICAL, NUMERIC, input_row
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

# --- the fixed numbers (preregistration E5c-weak-points-v2) ---
SESSIONS = ("asia", "london", "london_new_york_overlap", "new_york", "late")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOLD_EDGES = (15.0, 1440.0)
AFTER_LOSS_MINUTES = 15
NEWS_WINDOW_MINUTES = 15
LARGE_LOSS_PERCENTILE = 90
MIN_SEGMENT_TRADES = 15
MIN_REST_TRADES = 10
MIN_HISTORY_SEGMENTS = 30
MIN_HISTORY = 10
RESAMPLES = 2000
CONFIG_SEED = 20261226
BH_Q = 0.05
MIN_HALF_TRADES = 5
LARGE_SHARE = -0.01
MAX_REPORTED = 5
# E5d (E5d-model-explanations-v1): descriptive groups of features.md are never model-explanation
# weak points; a group needs c < 0 and a gain of at least 5 Score_B points (E5 A7's 5 points)
EXCLUDED_GROUPS = (
    "win_rate", "breakeven_wr", "realised_payoff", "trend_alignment", "trades_per_day_mean",
    "trades_per_day_max", "mfe_r", "planned_rr_median", "tp_hit_rate", "return_concentration",
    "median_hold_minutes", "long_share", "style", "main_session",
)  # fmt: skip
MODEL_MIN_POINTS = 5.0
MAX_RULE = 3
MIN_POINTS_LOST = 5.0
MERGE_AT = 0.5
RISK_PCT = 0.01
LOT_STEP = 0.01
MIN_LOT = 0.01
MAX_LOT = 50.0
WHAT_IF_AFTER_LOSS_MINUTES = 30
DETECTORS = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
TILT_PARTNERS = ("revenge", "martingale", "overtrading")
TOO_FEW_TRADES = "too_few_trades"
NOT_STABLE = "not_stable"
NO_BALANCE = "no_balance"
BEHAVIOURAL, CALENDAR, MODEL = "behavioural", "calendar", "model"
CALENDAR_PATTERNS = ("session:*", "weekday:*")
WHAT_IF_NOTE = "estimate: other trades assumed unchanged"
HINDSIGHT_NOTE = (
    "A weak point's own what-if is a hindsight estimate: its trades were chosen after the fact, so "
    "removing them overstates the gain. No prices were simulated and no new trades were added."
)
MODEL_WORDING = "lowers your outcome score compared with the average training trader"
SEGMENT_ADVICE = {
    "session:*": "seg_session", "weekday:*": "seg_weekday",
    "direction:long": "seg_direction_long", "direction:short": "seg_direction_short",
    "after_loss_15m": "seg_after_loss", "news_15m": "seg_news",
    "trend:aligned": "seg_trend_aligned", "trend:counter": "seg_trend_counter",
    "hold:scalper": "seg_hold_scalper", "hold:intraday": "seg_hold_intraday",
    "hold:swing": "seg_hold_swing", "volume:above_median": "seg_volume_above_median",
    "volume:at_or_below_median": "seg_volume_at_or_below_median",
    "day_after_large_loss": "seg_day_after_large_loss", "weekend_hold": "seg_weekend_hold",
    "with_initial_stop": "seg_with_initial_stop", "no_initial_stop": "seg_no_initial_stop",
}  # fmt: skip
WHAT_IF_ADVICE = {"fixed_1pct_risk": "whatif_fixed_1pct_risk",
                  "no_trade_30min_after_loss": "whatif_no_trade_30min_after_loss"}  # fmt: skip
# Layer A skip mapping (E5 A7, friday_close renamed weekend_hold)
RULE_MAPPING = {
    "no_sl_rate": ("segment:no_initial_stop", "detector:no_stop"),
    "weekend_hold_rate": ("segment:weekend_hold",),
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
# Layer B group skip mapping (E5c A7)
MODEL_MAPPING = {
    "no_sl_rate": ("segment:no_initial_stop", "detector:no_stop"),
    "weekend_hold_rate": ("segment:weekend_hold",),
    "news_entry_rate": ("segment:news_15m",),
    "trend_alignment": ("segment:trend:*",),
    "pnl_after_loss": ("segment:after_loss_15m", "detector:revenge"),
    "reentry_gap_after_loss": ("segment:after_loss_15m", "detector:revenge"),
    "same_side_reentry": ("segment:after_loss_15m", "detector:revenge"),
    "size_after_loss": ("detector:martingale",),
    "martingale_index": ("detector:martingale",),
    "tilt_score": ("detector:tilt",),
    "trades_per_day_mean": ("detector:overtrading",),
    "trades_per_day_max": ("detector:overtrading",),
    "trades_per_day_cv": ("detector:overtrading",),
    "loss_beyond_sl_rate": ("detector:stop_moved_away",),
    "risk_cv": ("segment:volume:*",),
    "median_hold_minutes": ("segment:hold:*",),
    "style": ("segment:hold:*",),
    "main_session": ("segment:session:*",),
    "long_share": ("segment:direction:*",),
}
SESSION_TITLES = {"asia": "the Asia session", "london": "the London session",
                  "london_new_york_overlap": "the London / New York overlap",
                  "new_york": "the New York session", "late": "the late session"}  # fmt: skip


def matches(ref: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(ref, p) for p in patterns)


def segment_advice(segment_id: str) -> str:
    for pattern, key in SEGMENT_ADVICE.items():
        if fnmatch.fnmatchcase(segment_id, pattern):
            return key
    raise KeyError(segment_id)


def detector_advice(group: list[str]) -> str:
    if {"revenge", "tilt"} & set(group):
        return "det_emotional_burst"
    return "det_" + min(group, key=DETECTORS.index)


def tier_of(segment_id: str | None) -> str:
    return CALENDAR if segment_id and matches(segment_id, CALENDAR_PATTERNS) else BEHAVIOURAL


# --- segments (A1) ---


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


def segments(history: History, settings: dict, calendar=None, facts=None) -> list[Segment]:
    """Every candidate segment of A1 (before eligibility), in a fixed order. ``facts``: the
    price facts by trade id (trend segments are absent without them)."""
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

    known = [t.stop_at_entry is not None for t in trades]
    add("with_initial_stop", "Trades opened with a stop",
        [t.stop_at_entry is True for t in trades], known)  # fmt: skip
    add("no_initial_stop", "Trades opened without a stop",
        [t.stop_at_entry is False for t in trades], known)  # fmt: skip

    if calendar is not None:
        series = set(settings["news_series"])
        covered = [t.open_utc is not None and calendar.covers(t.open_utc) for t in trades]
        near = [c and any(e.code in series for e in calendar.near(
                    t.open_utc, NEWS_WINDOW_MINUTES, importance=settings["news_importance"]))
                for t, c in zip(trades, covered, strict=True)]  # fmt: skip
        add("news_15m", "Trades entered within 15 minutes of high-impact news", near, covered)

    if facts:
        slopes = []
        for t in trades:
            f = facts.get(t.trade_id)
            ok = f is not None and f.covered and f.slope is not None and f.slope != 0
            slopes.append(((f.slope > 0) == (t.side == "buy")) if ok else None)
        sloped = [s is not None for s in slopes]
        if any(sloped):
            add("trend:aligned", "Trades with the H1 trend", [s is True for s in slopes], sloped)
            add("trend:counter", "Trades against the H1 trend",
                [s is False for s in slopes], sloped)  # fmt: skip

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

    add("day_after_large_loss", "Trades on the day after a large losing day", _day_after(trades))
    hour = settings["weekend_probe_hour"]
    add("weekend_hold", "Trades held through the weekend",
        [held_over_weekend(t, hour) for t in trades])  # fmt: skip
    return out


def _day_after(trades: tuple[Trade, ...]) -> list[bool]:
    daily: dict = defaultdict(float)
    for t in trades:
        daily[t.close_time.date()] += t.net_pnl
    losses = [-v for v in daily.values() if v < 0]
    if not losses:
        return [False] * len(trades)
    threshold = float(np.percentile(losses, LARGE_LOSS_PERCENTILE))
    big = sorted(d for d, v in daily.items() if v < 0 and -v > threshold)
    entry_days = sorted({t.open_time.date() for t in trades})
    targets = set()
    for d in big:
        later = [e for e in entry_days if e > d]
        if later:
            targets.add(later[0])
    return [t.open_time.date() in targets for t in trades]


# --- the test (A2-A4) ---


def segment_seed(segment_id: str, config_seed: int = CONFIG_SEED) -> int:
    digest = hashlib.sha256(f"{config_seed}:{segment_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def bootstrap_p(segment: np.ndarray, rest: np.ndarray, seed: int,
                resamples: int = RESAMPLES) -> float:  # fmt: skip
    """Two-sided bootstrap p of (segment mean - rest mean), both resampled independently:
    p = min(1, 2 x min((#{d* >= 0} + 1) / (B + 1), (#{d* <= 0} + 1) / (B + 1)))."""
    rng = np.random.default_rng(seed)
    a = segment[rng.integers(0, len(segment), size=(resamples, len(segment)))].mean(axis=1)
    b = rest[rng.integers(0, len(rest), size=(resamples, len(rest)))].mean(axis=1)
    d = a - b
    up = (int(np.sum(d >= 0)) + 1) / (resamples + 1)
    down = (int(np.sum(d <= 0)) + 1) / (resamples + 1)
    return min(1.0, 2 * min(up, down))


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
    trades: int  # with R
    rest_trades: int  # with R
    mean_r: float
    rest_mean_r: float
    p_value: float
    trade_ids: tuple[str, ...]  # every member trade (with or without R)
    net_pnl: float  # own net total of every member trade
    relative_money: float  # E5: (segment mean - rest mean) in money x member trades
    p_adjusted: float | None = None
    bh: bool = False
    stable: bool | None = None
    status: str = "tested"  # tested / kept / not_stable

    @property
    def below(self) -> bool:
        return self.mean_r < self.rest_mean_r


def eligible(members: np.ndarray, rest: np.ndarray) -> bool:
    return int(members.sum()) >= MIN_SEGMENT_TRADES and int(rest.sum()) >= MIN_REST_TRADES


def stable(members: np.ndarray, rest: np.ndarray, r: np.ndarray) -> bool:
    n = len(r)
    early, _ = split_counts(n)
    for part in (slice(0, early), slice(early, n)):
        m, o = members[part], rest[part]
        if m.sum() < MIN_HALF_TRADES or o.sum() < MIN_HALF_TRADES:
            return False
        if not r[part][m].mean() < r[part][o].mean():
            return False
    return True


def r_values(derived) -> tuple[np.ndarray, np.ndarray]:
    """(R with NaN where not computable, has-R mask) by trade index."""
    r = np.array([np.nan if v is None else float(v) for v in derived.r], dtype=float)
    return r, ~np.isnan(r)


def test_segments(evaluation, settings: dict) -> tuple[list[SegmentResult], int]:
    """A2-A4 on every eligible segment; also the number of trades without a computable R."""
    history = evaluation.history
    trades = history.trades
    r, has_r = r_values(evaluation.derived)
    pnl = np.array([t.net_pnl for t in trades], dtype=float)
    ids = [t.trade_id for t in trades]
    results, masks = [], []
    for seg in segments(history, settings, evaluation.calendar, evaluation.facts):
        members = seg.members & seg.defined & has_r
        rest = seg.defined & ~seg.members & has_r
        if not eligible(members, rest):
            continue
        p = bootstrap_p(r[members], r[rest], segment_seed(seg.id))
        money_members = seg.members & seg.defined
        money_rest = seg.defined & ~seg.members
        relative = (pnl[money_members].mean() - pnl[money_rest].mean()) * money_members.sum()
        results.append(SegmentResult(
            seg.id, seg.title, int(members.sum()), int(rest.sum()), float(r[members].mean()),
            float(r[rest].mean()), p,
            trade_ids=tuple(i for i, m in zip(ids, money_members, strict=True) if m),
            net_pnl=float(pnl[money_members].sum()), relative_money=float(relative)))  # fmt: skip
        masks.append((members, rest))
    rejected, adjusted = benjamini_hochberg([s.p_value for s in results])
    for s, (members, rest), rej, adj in zip(results, masks, rejected, adjusted, strict=True):
        s.p_adjusted, s.bh = adj, rej
        if rej and s.below:
            s.stable = stable(members, rest, np.where(has_r, r, 0.0))
            s.status = "kept" if s.stable else NOT_STABLE
    return results, int((~has_r).sum())


# --- detectors (A8) ---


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


# --- balances, drawdown and what-if (A5, A9) ---


def starting_balance(derived) -> float | None:
    """The balance just before the first closed trade (A5)."""
    trades = derived.history.trades
    if not trades:
        return None
    first = min(range(len(trades)), key=lambda i: (trades[i].close_time, trades[i].trade_id))
    return derived.balance_before_close[first]


def balance_summary(history: History, settings: dict) -> tuple[float | None, float | None]:
    """(final balance, maximum drawdown) with the engine's definitions."""
    if history.starting_balance is None:
        return None, None
    final = (history.starting_balance + sum(f.amount for f in history.cash_flows)
             + sum(t.net_pnl for t in history.trades))  # fmt: skip
    dd = max_drawdown(Inputs(derive(history, {}, settings), settings)).value
    return final, dd


def without(history: History, drop: set) -> History:
    return replace(history, trades=tuple(t for t in history.trades if t.trade_id not in drop))


def capped(history: History) -> tuple[History, float]:
    """E5 size cap (documented addition): volumes capped at the median rounded down to 0.01."""
    cap = max(MIN_LOT, math.floor(median(t.volume for t in history.trades) / LOT_STEP + 1e-9)
              * LOT_STEP)  # fmt: skip
    cap = round(cap, 2)
    trades = []
    for t in history.trades:
        if t.volume > cap:
            k = cap / t.volume
            t = replace(t, volume=cap, net_pnl=t.net_pnl * k, commission=t.commission * k,
                        swap=t.swap * k)  # fmt: skip
        trades.append(t)
    return replace(history, trades=tuple(trades)), cap


def _r(v, d=2):
    return None if v is None else round(float(v), d)


def _summary(before, after) -> dict:
    return {
        "final_balance_before": _r(before[0]),
        "final_balance_after": _r(after[0]),
        "max_drawdown_before": _r(before[1], 4),
        "max_drawdown_after": _r(after[1], 4),
    }


def own_what_if(history: History, settings: dict, ids: set, volume: bool, base) -> dict:
    """E5's per-weak-point skip and size cap (documented additions; hindsight estimate)."""
    out = {"hindsight_estimate": True, "skip": None, "skip_reason": None, "size_cap": None}
    if history.starting_balance is None:
        out["skip_reason"] = NO_BALANCE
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


def fixed_risk_replay(derived, risk_pct: float = RISK_PCT) -> tuple[History, int, int]:
    """(replayed history, trades affected, trades unchanged for want of a risk). Trades in open
    order; E_i is the replay balance before the trade (start + cash flows + replayed nets of the
    trades closed before its open)."""
    history = derived.history
    trades = history.trades
    flows = sorted(history.cash_flows, key=lambda f: f.time)
    done: list[tuple] = []  # (close_time, new net)
    out, affected, no_risk = [], 0, 0
    for i, t in enumerate(trades):
        balance = history.starting_balance + sum(f.amount for f in flows if f.time <= t.open_time)
        balance += sum(net for close, net in done if close <= t.open_time)
        risk = derived.risk[i]
        if not risk or risk <= 0 or balance <= 0 or t.volume <= 0:
            no_risk += 1
            out.append(t)
            done.append((t.close_time, t.net_pnl))
            continue
        lot = t.volume * risk_pct * balance / risk
        lot = min(MAX_LOT, max(MIN_LOT, round(round(lot / LOT_STEP) * LOT_STEP, 2)))
        k = lot / t.volume
        if abs(k - 1.0) > 1e-12:
            affected += 1
        new = replace(t, volume=lot, net_pnl=t.net_pnl * k, commission=t.commission * k,
                      swap=t.swap * k)  # fmt: skip
        out.append(new)
        done.append((t.close_time, new.net_pnl))
    return replace(history, trades=tuple(out)), affected, no_risk


def after_loss_ids(history: History, minutes: int = WHAT_IF_AFTER_LOSS_MINUTES) -> set[str]:
    """Trades opened within ``minutes`` after the close of any losing trade (original sequence)."""
    window = timedelta(minutes=minutes)
    losses = [t.close_time for t in history.trades if t.net_pnl < 0]
    out = set()
    for t in history.trades:
        if any(timedelta(0) <= t.open_time - c <= window for c in losses):
            out.add(t.trade_id)
    return out


def what_if_rules(evaluation, settings: dict) -> list[dict]:
    """The two decided replays (A9), in the guide's section 11 form."""
    history, derived = evaluation.history, evaluation.derived
    n = len(history.trades)
    rows = []
    for rule in ("fixed_1pct_risk", "no_trade_30min_after_loss"):
        row = {"rule": rule, "advice_key": WHAT_IF_ADVICE[rule], "status": "computed",
               "reason": None, "trades_affected": None, "net_pnl_before": None,
               "net_pnl_after": None, "max_drawdown_before": None, "max_drawdown_after": None,
               "approximation": rule == "fixed_1pct_risk", "note": WHAT_IF_NOTE}  # fmt: skip
        if rule == "fixed_1pct_risk":
            row["trades_unchanged_no_risk"] = None
        if n < MIN_HISTORY or history.starting_balance is None:
            row["status"] = "not_available"
            row["reason"] = TOO_FEW_TRADES if n < MIN_HISTORY else NO_BALANCE
            rows.append(row)
            continue
        before = balance_summary(history, settings)
        if rule == "fixed_1pct_risk":
            after_h, affected, no_risk = fixed_risk_replay(derived)
            row["trades_unchanged_no_risk"] = no_risk
        else:
            drop = after_loss_ids(history)
            after_h, affected = without(history, drop), len(drop)
        after = balance_summary(after_h, settings)
        row.update({"trades_affected": affected,
                    "net_pnl_before": _r(sum(t.net_pnl for t in history.trades)),
                    "net_pnl_after": _r(sum(t.net_pnl for t in after_h.trades)),
                    "max_drawdown_before": _r(before[1], 4),
                    "max_drawdown_after": _r(after[1], 4)})  # fmt: skip
        rows.append(row)
    return rows


# --- model explanation (A7) ---


def group_of(column: str) -> str:
    return column.split("__missing")[0].split("=")[0]


GROUPS = tuple(dict.fromkeys([*NUMERIC, *CATEGORICAL]))


def sigmoid(x: float) -> float:
    e = math.exp(-abs(x))
    return 1.0 / (1.0 + e) if x >= 0 else e / (1.0 + e)


def delta(logit: float, c: float) -> float:
    """E5d A2: the Score_B points gained if the group were at the training average (its
    contribution removed): 100 x (sigmoid(z - c) - sigmoid(z))."""
    return 100.0 * (sigmoid(logit - c) - sigmoid(logit))


def contributions(features: dict, model) -> dict:
    """Exact Layer B contributions in log-odds: coef_j x z_j summed per feature group; the
    intercept and the E4c offset apart. Their total is the Layer B logit."""
    from app.trader.classifier import input_columns

    z = model.transform(input_row(features)[None, :])[0]
    c = model.coef * z
    sums: dict = defaultdict(float)
    for col, v in zip(input_columns(), c, strict=True):
        sums[group_of(col)] += float(v)
    logit = float(model.intercept + model.offset + c.sum())
    groups = sorted(({"group": g, "contribution": sums[g], "delta": delta(logit, sums[g])}
                     for g in GROUPS), key=lambda x: (x["contribution"], x["group"]))  # fmt: skip
    return {"unit": "log-odds", "intercept": float(model.intercept), "offset": float(model.offset),
            "logit": logit, "groups": groups}  # fmt: skip


# --- ordering, slots and the model weak points (A6, A7) ---


def rank(money: list[dict]) -> list[dict]:
    """Behavioural tier first, then calendar; most money lost first; ties by id."""
    return sorted(money, key=lambda w: (w["tier"] != BEHAVIOURAL, w["net_pnl"], w["id"]))


def fill(money: list[dict], model: list[dict]) -> list[dict]:
    """The reported weak points: money first, model explanations in the slots left; at most 5."""
    reported = money[:MAX_REPORTED]
    return reported + model[: MAX_REPORTED - len(reported)]


def references(items: list[dict]) -> set[str]:
    refs = set()
    for w in items:
        refs |= {f"detector:{d}" for d in w.get("detectors", ())}
        refs |= {f"segment:{s['segment']}" for s in w.get("segments", ())}
    return refs


def model_items(contrib: dict | None, refs: set[str], features: dict) -> list[dict]:
    """E5d: behavioural groups (descriptive ones excluded) with c < 0 and a gain of at least 5
    Score_B points, largest gain first, skipping a group the mapping links to a reported money
    weak point."""
    out = []
    if contrib is None:
        return out
    chosen = [g for g in contrib["groups"] if g["group"] not in EXCLUDED_GROUPS
              and g["contribution"] < 0 and g["delta"] >= MODEL_MIN_POINTS]  # fmt: skip
    for g in sorted(chosen, key=lambda g: (-g["delta"], g["group"])):
        if any(matches(ref, MODEL_MAPPING.get(g["group"], ())) for ref in refs):
            continue
        value = features.get(g["group"])
        out.append({"id": f"model:{g['group']}", "kind": MODEL, "tier": MODEL,
                    "advice_key": f"model_{g['group']}", "title": f"{g['group']} {MODEL_WORDING}",
                    "group": g["group"], "contribution": g["contribution"], "delta": g["delta"],
                    "value": getattr(value, "value", value)})  # fmt: skip
    return out


# --- the analysis ---


@dataclass
class Analysis:
    status: str
    reason: str | None
    segments_status: str
    segments_reason: str | None
    start: float | None = None
    tested: list[SegmentResult] = field(default_factory=list)
    r_excluded: int = 0
    money: list[dict] = field(default_factory=list)  # every money weak point passing A5, ordered
    dropped_large: list[str] = field(default_factory=list)  # ids failing the -1% rule
    model: list[dict] = field(default_factory=list)  # every selected model explanation
    items: list[dict] = field(default_factory=list)  # the reported weak points (at most 5)
    rule: list[dict] = field(default_factory=list)
    contributions: dict | None = None
    kept_segments_large: int = 0


def _mean_r(r, has_r, mask):
    m = mask & has_r
    rest = ~mask & has_r
    return (float(r[m].mean()) if m.any() else None,
            float(r[rest].mean()) if rest.any() else None)  # fmt: skip


def analyse(evaluation, rule_result, config, statuses: dict, layer_b=None,
            select=None) -> Analysis:  # fmt: skip
    """``select``: the model-explanation selection (default: E5d's ``model_items``; the E5c
    evaluation passes its frozen rule)."""
    history = evaluation.history
    n = len(history.trades)
    settings = config.features
    contrib = None
    if layer_b is not None and n >= MIN_HISTORY:
        values = {k: getattr(f, "value", f) for k, f in evaluation.features.items()}
        contrib = contributions(values, layer_b.model)
    if n < MIN_HISTORY:
        return Analysis("not_assessed", TOO_FEW_TRADES, "not_tested", TOO_FEW_TRADES)
    tested, r_excluded = [], 0
    seg_status, seg_reason = "not_tested", TOO_FEW_TRADES
    if n >= MIN_HISTORY_SEGMENTS:
        tested, r_excluded = test_segments(evaluation, settings)
        seg_status, seg_reason = "tested", None
    start = starting_balance(evaluation.derived)
    base = balance_summary(history, settings)
    r, has_r = r_values(evaluation.derived)
    ids = [t.trade_id for t in history.trades]
    pnl = np.array([t.net_pnl for t in history.trades], dtype=float)

    def money_of(chosen: set) -> dict:
        mask = np.array([i in chosen for i in ids], dtype=bool)
        mean_r, rest_r = _mean_r(r, has_r, mask)
        relative = None
        if mask.any() and (~mask).any():
            relative = float((pnl[mask].mean() - pnl[~mask].mean()) * mask.sum())
        return {"trades": int(mask.sum()), "net_pnl": float(pnl[mask].sum()), "mean_r": mean_r,
                "rest_mean_r": rest_r, "relative_money": relative}  # fmt: skip

    weak: list[dict] = []
    for group in detector_groups(evaluation.detectors):
        chosen = set().union(*(evaluation.detectors[d].trade_ids for d in group))
        title = ("emotional burst after losses" if {"revenge", "tilt"} & set(group)
                 else " + ".join(group))  # fmt: skip
        weak.append(
            {
                "id": "detector:" + "+".join(group),
                "kind": "detector",
                "tier": BEHAVIOURAL,
                "advice_key": detector_advice(group),
                "title": title,
                "detectors": group,
                "segments": [],
                "trade_ids": sorted(chosen),
                **money_of(chosen),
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
                 "rest_trades": seg.rest_trades, "mean_r": seg.mean_r,
                 "rest_mean_r": seg.rest_mean_r, "p_value": seg.p_value,
                 "p_adjusted": seg.p_adjusted, "net_pnl": seg.net_pnl}  # fmt: skip
        if best is not None:
            best["segments"].append({**stats, "overlap": best_ov})
            continue
        weak.append(
            {
                "id": f"segment:{seg.id}",
                "kind": "segment",
                "tier": tier_of(seg.id),
                "advice_key": segment_advice(seg.id),
                "title": seg.title,
                "detectors": [],
                "segments": [stats],
                "trade_ids": list(seg.trade_ids),
                **money_of(set(seg.trade_ids)),
                "validation_status": [],
            }
        )
    money, dropped = [], []
    for w in weak:
        share = None if not start else w["net_pnl"] / start
        w["net_pnl_share_of_start"] = share
        if share is not None and share <= LARGE_SHARE:
            money.append(w)
        else:
            dropped.append(w["id"])
    money = rank(money)
    for w in money:
        volume = any(s["segment"] == "volume:above_median" for s in w["segments"])
        w["what_if"] = own_what_if(history, settings, set(w["trade_ids"]), volume, base)
        w["final_balance_without"] = (w["what_if"]["skip"] or {}).get("final_balance_after")
    kept_large = sum(1 for w in money for s in w["segments"])

    model = (select or model_items)(contrib, references(money[:MAX_REPORTED]), evaluation.features)
    items = fill(money, model)
    refs = references(items)

    rule = []
    if rule_result is not None and rule_result.points_lost:
        specs = config.score["features"]
        for item in rule_result.points_lost:
            name = item["feature"]
            if name.startswith("cap:") or item["points_lost"] < MIN_POINTS_LOST:
                continue
            if refs & set(RULE_MAPPING.get(name, ())):
                continue
            rule.append(
                {
                    "feature": name,
                    "advice_key": f"rule_{name}",
                    "value": evaluation.features[name].value,
                    "anchors": specs[name]["anchors"],
                    "points_lost": item["points_lost"],
                }
            )
            if len(rule) == MAX_RULE:
                break
    return Analysis("assessed", None, seg_status, seg_reason, start, tested, r_excluded, money,
                    dropped, model, items, rule, contrib, kept_large)  # fmt: skip


# --- the report sections ---


def _segment_out(s: dict) -> dict:
    out = {"segment": s["segment"], "title": s["title"], "trades": s["trades"],
           "rest_trades": s["rest_trades"], "mean_r": _r(s["mean_r"], 4),
           "rest_mean_r": _r(s["rest_mean_r"], 4), "p_value": _r(s["p_value"], 4),
           "p_adjusted": _r(s["p_adjusted"], 4), "net_pnl": _r(s["net_pnl"])}  # fmt: skip
    if "overlap" in s:
        out["overlap"] = _r(s["overlap"], 4)
    return out


def _item_out(w: dict) -> dict:
    if w["kind"] == MODEL:
        value = w["value"]
        return {"id": w["id"], "kind": MODEL, "tier": MODEL, "advice_key": w["advice_key"],
                "title": w["title"], "detectors": [],
                "evidence": {"group": w["group"],
                             "contribution_log_odds": _r(w["contribution"], 4),
                             "outcome_score_points": _r(w.get("delta"), 2),
                             "value": value if isinstance(value, str) or value is None
                             else _r(value, 4)},
                "validation_status": [], "what_if": None}  # fmt: skip
    return {"id": w["id"], "kind": w["kind"], "tier": w["tier"], "advice_key": w["advice_key"],
            "title": w["title"], "detectors": w["detectors"],
            "evidence": {"trades": w["trades"], "trade_ids": w["trade_ids"],
                         "net_pnl": _r(w["net_pnl"]),
                         "net_pnl_share_of_start": _r(w["net_pnl_share_of_start"], 4),
                         "mean_r": _r(w["mean_r"], 4), "rest_mean_r": _r(w["rest_mean_r"], 4),
                         "relative_money": _r(w["relative_money"]),
                         "final_balance_without": w["final_balance_without"],
                         "segments": [_segment_out(s) for s in w["segments"]]},
            "validation_status": w["validation_status"], "what_if": w["what_if"]}  # fmt: skip


def section(analysis: Analysis) -> dict:
    """The report's weak_points field."""
    tested = analysis.tested
    funnel = {
        "eligible": len(tested),
        "below_rest": sum(s.below for s in tested),
        "significant_before_bh": sum(s.below and s.p_value <= BH_Q for s in tested),
        "significant_after_bh": sum(s.bh and s.below for s in tested),
        "kept": sum(s.status == "kept" for s in tested),
        "kept_after_large_rule": analysis.kept_segments_large,
        "dropped_not_stable": sorted(s.id for s in tested if s.status == NOT_STABLE),
        "r_excluded": analysis.r_excluded,
    }
    rule = [{"feature": x["feature"], "advice_key": x["advice_key"],
             "value": x["value"] if isinstance(x["value"], str) else _r(x["value"], 4),
             "anchors": x["anchors"], "points_lost": _r(x["points_lost"])}
            for x in analysis.rule]  # fmt: skip
    candidates = len(analysis.money) + len(analysis.model)
    return {
        "status": analysis.status,
        "reason": analysis.reason,
        "starting_balance": _r(analysis.start),
        "segments": {
            "status": analysis.segments_status,
            "reason": analysis.segments_reason,
            **funnel,
        },
        "items": [_item_out(w) for w in analysis.items],
        "not_shown": max(0, candidates - len(analysis.items)),
        "dropped_below_large_rule": sorted(analysis.dropped_large),
        "rule_score": rule,
        "note": HINDSIGHT_NOTE,
    }


def contributions_section(analysis: Analysis) -> dict | None:
    c = analysis.contributions
    if c is None:
        return None
    return {"unit": c["unit"], "intercept": _r(c["intercept"], 6), "offset": _r(c["offset"], 6),
            "logit": _r(c["logit"], 6),
            "groups": [{"group": g["group"], "contribution": _r(g["contribution"], 6),
                        "delta": _r(g["delta"], 4)} for g in c["groups"]]}  # fmt: skip


def weak_points(evaluation, rule_result, config, statuses: dict, layer_b=None) -> dict:
    """(weak_points section, contributions for scores.outcome_score, top-level what_if list)."""
    a = analyse(evaluation, rule_result, config, statuses, layer_b)
    return {
        "weak_points": section(a),
        "contributions": contributions_section(a),
        "what_if": what_if_rules(evaluation, config.features),
    }
