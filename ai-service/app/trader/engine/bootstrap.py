"""The final score's bootstrap band (decision 77, preregistrations E4b-final-v1 A7 and
E4c-corrections-v1 A2).

A resample is a day-block bootstrap of the trader's closed trades. The blocks are the trading
days (the entry's date on the history clock). The resampled history keeps the original sequence
of trading days as slots; slot k is filled with the trades of one day drawn with replacement and
moved by the whole number of days between the two dates. Cash flows and the starting balance stay
as they are. Which days a slot may draw from (``method``):

    weekday  the days of the slot's weekday, so a day moves by whole weeks and weekend holds,
             sessions and the spacing of trading days stay as they were; used only when every
             weekday present has at least 2 trading days
    pooled   all of the trader's trading days; used otherwise, since a weekday with a single
             trading day cannot vary (E4c)

Fewer than 3 trading days: no band (reason ``too_few_trading_days``).

Per-trade facts that need prices (excursions, ATR, trend, chase, spread) and the news check of
each entry are computed once, for the real history, and reused: a resample only re-aggregates.
Two features are handled differently inside a resample, for time:

    edge_pvalue      not computed: it is neither a Layer A scored feature nor a Layer B input
    skill_vs_random  the same definition (1,000 random-direction copies), vectorised in numpy
                     with the resample's own random stream instead of Python's ``random``

The band is the 5th to 95th percentile of the resamples' final scores. Resamples with fewer
than the engine's minimum of closed trades are left out and counted.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from app.trader.engine.derive import derive
from app.trader.engine.detectors import run_detectors
from app.trader.engine.features import FEATURES, Feature, Inputs, ok
from app.trader.engine.history import History, Trade

SKIPPED = ("edge_pvalue",)
MIN_TRADING_DAYS = 3
MIN_DAYS_PER_WEEKDAY = 2
TOO_FEW_DAYS = "too_few_trading_days"
TOO_FEW_RESAMPLES = "too_few_usable_resamples"
METHODS = {
    "weekday": "day-block bootstrap of the closed trades (days drawn from the same weekday)",
    "pooled": "day-block bootstrap of the closed trades (days drawn from all trading days)",
}


@dataclass(frozen=True)
class Band:
    low: float | None
    high: float | None
    resamples: int  # asked for
    used: int  # with at least the minimum of closed trades
    seed: int
    reason: str | None = None
    method: str | None = None  # "weekday" or "pooled"; None when no resample was drawn


def day_slots(history: History) -> tuple[list, dict]:
    """The trading days in order, and the trade indexes of each day."""
    blocks: dict = defaultdict(list)
    for i, t in enumerate(history.trades):
        blocks[t.open_time.date()].append(i)
    return sorted(blocks), blocks


def method_for(days: list) -> str:
    """weekday when every weekday present has at least 2 trading days, else pooled."""
    counts: dict[int, int] = defaultdict(int)
    for d in days:
        counts[d.weekday()] += 1
    return "weekday" if min(counts.values()) >= MIN_DAYS_PER_WEEKDAY else "pooled"


def draw_days(days: list, resamples: int, seed: int, method: str = "weekday") -> np.ndarray:
    """For each resample and slot, the index (into ``days``) of the day that fills it: drawn
    uniformly from the days with the slot's weekday (weekday) or from all days (pooled).
    Shape (resamples, len(days))."""
    rng = np.random.default_rng(seed)
    if method == "pooled":
        return rng.integers(0, len(days), size=(resamples, len(days)), dtype=np.int64)
    out = np.zeros((resamples, len(days)), dtype=np.int64)
    by_weekday: dict[int, list[int]] = defaultdict(list)
    for j, d in enumerate(days):
        by_weekday[d.weekday()].append(j)
    for weekday in range(7):  # a fixed order, so the draws depend on the seed only
        members = by_weekday.get(weekday)
        if not members:
            continue
        pool = np.asarray(members)
        out[:, pool] = pool[rng.integers(0, len(pool), size=(resamples, len(pool)))]
    return out


class _ShiftedCalendar:
    """The calendar seen from moved entries: each moved entry time answers as the original. The
    answers are kept per original time, so each entry is looked up once for all resamples."""

    def __init__(self, calendar) -> None:
        self._calendar = calendar
        self._original: dict = {}
        self._covers: dict = {}
        self._near: dict = {}
        self.coverage_from = calendar.coverage_from
        self.coverage_to = calendar.coverage_to

    def use(self, original_time: dict) -> _ShiftedCalendar:
        self._original = original_time
        return self

    def covers(self, when_utc) -> bool:
        when = self._original.get(when_utc, when_utc)
        hit = self._covers.get(when)
        if hit is None:
            hit = self._covers[when] = self._calendar.covers(when)
        return hit

    def near(self, when_utc, minutes, importance=None):
        key = (self._original.get(when_utc, when_utc), minutes, importance)
        hit = self._near.get(key)
        if hit is None:
            hit = self._near[key] = self._calendar.near(key[0], minutes, importance=importance)
        return hit


def skill_vs_random_fast(trades, history: History, settings: dict, rng) -> Feature | None:
    """skill_vs_random's definition, vectorised; None when the engine would not compute it."""
    if not history.money_from_prices or len(trades) < settings["min_qualifying"]:
        return None
    vol = np.asarray([t.volume for t in trades])
    move = np.asarray([t.exit_price - t.entry_price for t in trades]) * vol * history.contract_size
    net = np.asarray([t.net_pnl for t in trades])
    direction = np.asarray([t.direction for t in trades])
    fixed = float((net - direction * move).sum())
    actual = float(net.sum())
    copies = settings["random_traders"]
    # one fair random bit per copy and trade
    n = len(trades)
    bits = np.unpackbits(np.frombuffer(rng.bytes((copies * n + 7) // 8), dtype=np.uint8))
    signs = np.where(bits[: copies * n].reshape(copies, n) == 1, 1.0, -1.0)
    totals = fixed + signs @ move
    ties = np.abs(totals - actual) < 1e-9
    below = (totals < actual) & ~ties
    return ok(float((below.sum() + 0.5 * ties.sum()) / copies), len(trades))


def _moved(src: Trade, slot: int, shift: timedelta) -> Trade:
    """A copy of ``src`` moved by ``shift`` with a new id (what dataclasses.replace gives, without
    re-running the constructor: every field is copied, then five are set)."""
    t = object.__new__(Trade)
    fields = dict(src.__dict__)
    fields["trade_id"] = f"{src.trade_id}~{slot}"
    fields["open_time"] = src.open_time + shift
    fields["close_time"] = src.close_time + shift
    if src.open_utc is not None:
        fields["open_utc"] = src.open_utc + shift
    if src.close_utc is not None:
        fields["close_utc"] = src.close_utc + shift
    object.__setattr__(t, "__dict__", fields)
    return t


def resample_histories(history: History, resamples: int, seed: int, method: str | None = None):
    """Yield (history, original id by new id, original entry time by moved entry time)."""
    days, blocks = day_slots(history)
    draws = draw_days(days, resamples, seed, method or method_for(days))
    trades = history.trades
    cache: dict = {}
    for row in draws:
        moved, origin, times = [], {}, {}
        for k, j in enumerate(row):
            delta = days[k] - days[j]
            for i in blocks[days[j]]:
                key = (i, k)
                t = cache.get(key)
                if t is None:
                    t = cache[key] = _moved(trades[i], k, timedelta(days=delta.days))
                moved.append(t)
                origin[t.trade_id] = trades[i].trade_id
                if t.open_utc is not None:
                    times[t.open_utc] = trades[i].open_utc
        moved.sort(key=lambda t: (t.open_time, t.trade_id))
        yield (
            History(
                tuple(moved),
                history.currency,
                history.contract_size,
                history.starting_balance,
                history.cash_flows,
                history.symbol,
                history.issues,
            ),
            origin,
            times,
        )


def resample_scores(evaluation, config, score_fn, resamples: int, seed: int, method=None):
    """Final scores of the resamples. ``evaluation``: the real history's Evaluation (its price
    facts are reused); ``score_fn(features, detectors, trades)`` -> final score or None."""
    s = config.features
    rng = np.random.default_rng(seed + 1)
    specs = [spec for spec in FEATURES if spec.name not in SKIPPED]
    price_reason = evaluation.price_reason
    shifted = None if evaluation.calendar is None else _ShiftedCalendar(evaluation.calendar)
    out: list[float] = []
    for history, origin, times in resample_histories(evaluation.history, resamples, seed, method):
        if len(history.trades) < config.minimum["no_score_below"]:
            continue
        facts = {new: evaluation.facts[old] for new, old in origin.items()
                 if old in evaluation.facts}  # fmt: skip
        atr = {k: f.atr for k, f in facts.items() if f.covered and f.atr}
        derived = derive(history, atr, s)
        calendar = None if shifted is None else shifted.use(times)
        x = Inputs(derived, s, facts, price_reason, calendar)
        features = {}
        for spec in specs:
            if spec.name == "skill_vs_random":
                fast = skill_vs_random_fast(history.trades, history, s, rng)
                features[spec.name] = fast if fast is not None else spec.function(x)
            else:
                features[spec.name] = spec.function(x)
        detectors = run_detectors(derived, config.detectors, s)
        value = score_fn(features, detectors, len(history.trades))
        if value is not None:
            out.append(value)
    return out


def band(
    scores: list[float], resamples: int, seed: int, low_pct=5.0, high_pct=95.0, method=None
) -> Band:
    if len(scores) < max(2, resamples // 2):
        return Band(None, None, resamples, len(scores), seed, TOO_FEW_RESAMPLES, method)
    lo, hi = np.percentile(np.asarray(scores), [low_pct, high_pct])
    return Band(float(lo), float(hi), resamples, len(scores), seed, None, method)
