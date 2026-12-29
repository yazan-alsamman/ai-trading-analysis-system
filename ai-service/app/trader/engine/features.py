"""The feature engine (guide Section 4, decision 70): five scored axes and the descriptive
strategy profile. Every feature is a pure function of ``Inputs`` and returns a ``Feature``:
a value, or ``value=None`` with a reason. Unavailable is never zero (design rule 3).

Definitions, units and unavailable cases: docs/trader/features.md. Shares and percentages are
fractions (0.01 = 1%).
"""

import math
import random
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from heapq import heappop, heappush
from zoneinfo import ZoneInfo

from app.trader.engine.derive import Derived
from app.trader.engine.history import History, Trade
from app.trader.engine.prices import PriceFacts
from app.trader.engine.stats import cv, entropy01, fmean, median, quantile, spearman, stdev

AXES = ("risk", "discipline", "psychology", "entry_quality", "performance")

# reasons, written once
NO_MONEY = "money at risk needs a USD account and a known contract size"
NO_BALANCE = "the balance before each trade is unknown"
FEW = "too few qualifying trades ({n} of at least {need})"
GOLD_ONLY = "gold only: the engine reads one symbol (decision 67)"
NO_CALENDAR = "no economic calendar"
NO_UTC = "the report's clock offset is unknown (it is measured from prices)"
BEFORE_CALENDAR = "entries outside the economic calendar's coverage ({start} to {end})"


@dataclass(frozen=True)
class Feature:
    value: float | str | None
    reason: str | None = None
    n: int = 0  # qualifying observations behind the value
    note: str | None = None  # how it was computed, when there is a choice


def ok(value: float | str, n: int, note: str | None = None) -> Feature:
    return Feature(value, None, n, note)


def na(reason: str, n: int = 0) -> Feature:
    return Feature(None, reason, n)


@dataclass(frozen=True)
class Inputs:
    derived: Derived
    settings: dict  # the config's [features] table
    facts: dict[str, PriceFacts] = field(default_factory=dict)  # by trade id
    price_reason: str | None = "no prices for the period"  # why facts is empty, if it is
    calendar: object | None = None  # app.trader.news.Calendar

    @property
    def history(self) -> History:
        return self.derived.history

    @property
    def trades(self) -> tuple[Trade, ...]:
        return self.derived.history.trades

    @property
    def need(self) -> int:
        return self.settings["min_qualifying"]

    def few(self, n: int) -> Feature:
        return na(FEW.format(n=n, need=self.need), n)


def _wins(trades) -> list[Trade]:
    return [t for t in trades if t.net_pnl > 0]


def _losses(trades) -> list[Trade]:
    return [t for t in trades if t.net_pnl < 0]


def risk_shares(x: Inputs) -> list[float] | Feature:
    """risk_i / E_i of the trades with a stop at entry, or the reason there are none."""
    h, d = x.history, x.derived
    if not h.money_from_prices:
        return na(NO_MONEY)
    if h.starting_balance is None:
        return na(NO_BALANCE)
    return [
        risk / equity
        for risk, equity in zip(d.stop_risk, d.balance_before, strict=True)
        if risk is not None and equity is not None and equity > 0
    ]


# --- risk management (guide 4.1) ------------------------------------------------------------


def no_sl_rate(x: Inputs) -> Feature:
    known = [t.had_stop for t in x.trades if t.had_stop is not None]
    if len(known) < x.need:
        return x.few(len(known))
    return ok(known.count(False) / len(known), len(known))


def risk_pct_median(x: Inputs) -> Feature:
    shares = risk_shares(x)
    if isinstance(shares, Feature):
        return shares
    return ok(median(shares), len(shares)) if len(shares) >= x.need else x.few(len(shares))


def risk_pct_p95(x: Inputs) -> Feature:
    shares = risk_shares(x)
    if isinstance(shares, Feature):
        return shares
    if len(shares) < x.need:
        return x.few(len(shares))
    return ok(quantile(shares, 0.95), len(shares))


def max_loss_pct(x: Inputs) -> Feature:
    """The worst single result as a share of the balance before it, as a positive number (0 when
    no trade lost)."""
    if x.history.starting_balance is None:
        return na(NO_BALANCE)
    pairs = [
        (t.net_pnl, e)
        for t, e in zip(x.trades, x.derived.balance_before, strict=True)
        if e and e > 0
    ]
    if len(pairs) < x.need:
        return x.few(len(pairs))
    return ok(max(0.0, max(-net / e for net, e in pairs)), len(pairs))


def planned_rr_median(x: Inputs) -> Feature:
    ratios = [
        abs(t.tp_initial - t.entry_price) / abs(t.entry_price - t.sl_initial)
        for t in x.trades
        if t.initial_known and t.sl_initial is not None and t.tp_initial is not None
    ]
    return ok(median(ratios), len(ratios)) if len(ratios) >= x.need else x.few(len(ratios))


def realised_payoff(x: Inputs) -> Feature:
    wins, losses = _wins(x.trades), _losses(x.trades)
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    if not wins or not losses:
        return na("needs at least one winning and one losing trade", len(x.trades))
    avg_win = fmean(t.net_pnl for t in wins)
    avg_loss = fmean(t.net_pnl for t in losses)
    return ok(avg_win / abs(avg_loss), len(x.trades))


def loss_beyond_sl_rate(x: Inputs) -> Feature:
    if not x.history.money_from_prices:
        return na(NO_MONEY)
    limit = x.settings["loss_beyond_sl_r"]
    rs = [
        t.net_pnl / risk
        for t, risk in zip(x.trades, x.derived.stop_risk, strict=True)
        if risk and t.net_pnl < 0
    ]
    if len(rs) < x.need:
        return x.few(len(rs))
    return ok(sum(r < limit for r in rs) / len(rs), len(rs))


def max_drawdown(x: Inputs) -> Feature:
    """Largest fall of the trading-only equity index: each close multiplies it by
    1 + net / balance just before the close, so deposits and withdrawals are not drawdowns."""
    if x.history.starting_balance is None:
        return na(NO_BALANCE)
    order = sorted(
        range(len(x.trades)), key=lambda i: (x.trades[i].close_time, x.trades[i].trade_id)
    )
    index, peak, worst, n = 1.0, 1.0, 0.0, 0
    for i in order:
        base = x.derived.balance_before_close[i]
        if base is None or base <= 0:
            continue
        index *= max(0.0, 1 + x.trades[i].net_pnl / base)
        n += 1
        peak = max(peak, index)
        worst = max(worst, 1 - index / peak)
    return ok(worst, n) if n >= x.need else x.few(n)


def _open_sets(trades: tuple[Trade, ...]):
    """For each trade (by open time): the indexes of the trades open at its entry, itself
    included (a trade closed at that same moment is no longer open)."""
    active: list[tuple[datetime, int]] = []
    for i, t in enumerate(trades):
        while active and active[0][0] <= t.open_time:
            heappop(active)
        heappush(active, (t.close_time, i))
        yield i, [j for _, j in active]


def exposure_peak(x: Inputs) -> Feature:
    h, d = x.history, x.derived
    if not h.money_from_prices:
        return na(NO_MONEY)
    if h.starting_balance is None:
        return na(NO_BALANCE)
    values = []
    for i, open_now in _open_sets(x.trades):
        equity = d.balance_before[i]
        risks = [d.risk[j] for j in open_now]
        if equity is None or equity <= 0 or any(r is None for r in risks):
            continue
        values.append(sum(risks) / equity)
    return ok(max(values), len(values)) if len(values) >= x.need else x.few(len(values))


def leverage_used_p95(x: Inputs) -> Feature:
    h, d = x.history, x.derived
    if not h.money_from_prices:
        return na(NO_MONEY)
    if h.starting_balance is None:
        return na(NO_BALANCE)
    values = []
    for i, open_now in _open_sets(x.trades):
        equity = d.balance_before[i]
        if equity is None or equity <= 0:
            continue
        notional = sum(
            x.trades[j].volume * h.contract_size * x.trades[j].entry_price for j in open_now
        )
        values.append(notional / equity)
    if len(values) < x.need:
        return x.few(len(values))
    return ok(quantile(values, 0.95), len(values))


# --- discipline (guide 4.2) -----------------------------------------------------------------


def risk_cv(x: Inputs) -> Feature:
    """Population sd / mean of risk_i / E_i over the trades with an initial stop (v2, B3). A
    trader who risks a fixed share has varying lots because stop distances vary; this measures
    the risk, not the lot. No fallback to volume: unavailable below the minimum."""
    shares = risk_shares(x)
    if isinstance(shares, Feature):
        return shares
    if len(shares) < x.need:
        return x.few(len(shares))
    value = cv(shares)
    return ok(value, len(shares)) if value is not None else na("zero risk", len(shares))


def _per_day(x: Inputs) -> list[int]:
    return list(Counter(t.open_time.date() for t in x.trades).values())


def trades_per_day_mean(x: Inputs) -> Feature:
    days = _per_day(x)
    return ok(fmean(days), len(days)) if len(days) >= x.need else x.few(len(days))


def trades_per_day_max(x: Inputs) -> Feature:
    days = _per_day(x)
    return ok(float(max(days)), len(days)) if len(days) >= x.need else x.few(len(days))


def trades_per_day_cv(x: Inputs) -> Feature:
    days = _per_day(x)
    return ok(cv(days), len(days)) if len(days) >= x.need else x.few(len(days))


def disposition_ratio(x: Inputs) -> Feature:
    wins = [t.hold_minutes for t in _wins(x.trades)]
    losses = [t.hold_minutes for t in _losses(x.trades)]
    n = min(len(wins), len(losses))
    if n < x.need:
        return x.few(n)
    if median(wins) == 0:
        return na("winners' median holding time is zero", n)
    return ok(median(losses) / median(wins), len(wins) + len(losses))


def hour_entropy(x: Inputs) -> Feature:
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    counts = Counter(t.open_time.hour for t in x.trades)
    return ok(entropy01([counts.get(h, 0) for h in range(24)]), len(x.trades))


def symbol_count(x: Inputs) -> Feature:
    return na(GOLD_ONLY)


def symbol_hhi(x: Inputs) -> Feature:
    return na(GOLD_ONLY)


def tp_hit_rate(x: Inputs) -> Feature:
    tol = x.settings["tp_hit_tolerance_r"]
    qualifying = [t for t in x.trades if t.tp_final is not None and t.stop_at_entry is True]
    if len(qualifying) < x.need:
        return x.few(len(qualifying))
    hits = sum(
        abs(t.exit_price - t.tp_final) <= tol * abs(t.entry_price - t.sl_initial)
        for t in qualifying
    )
    return ok(hits / len(qualifying), len(qualifying))


def early_close_rate(x: Inputs) -> Feature:
    fraction = x.settings["early_close_fraction"]
    winners = [t for t in _wins(x.trades) if t.initial_known and t.tp_initial is not None]
    if len(winners) < x.need:
        return x.few(len(winners))
    early = sum(
        t.direction * (t.exit_price - t.entry_price) < fraction * abs(t.tp_initial - t.entry_price)
        for t in winners
    )
    return ok(early / len(winners), len(winners))


def held_over_weekend(t: Trade, hour: int) -> bool:
    day = t.open_time.date()
    saturday = day + timedelta(days=(5 - day.weekday()) % 7)
    probe = datetime(saturday.year, saturday.month, saturday.day, hour)
    if probe < t.open_time:
        probe += timedelta(days=7)
    return probe <= t.close_time


def weekend_hold_rate(x: Inputs) -> Feature:
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    hour = x.settings["weekend_probe_hour"]
    held = sum(held_over_weekend(t, hour) for t in x.trades)
    return ok(held / len(x.trades), len(x.trades))


# --- psychology (guide 4.3) -----------------------------------------------------------------


class Sequence:
    """Who came before whom: trades by close time, and the last close known at each entry."""

    def __init__(self, trades: tuple[Trade, ...]) -> None:
        self.trades = trades
        self.by_close = sorted(
            range(len(trades)), key=lambda i: (trades[i].close_time, trades[i].trade_id)
        )
        self.close_times = [trades[i].close_time for i in self.by_close]
        self.open_times = [t.open_time for t in trades]

    def previous_close(self, j: int) -> int | None:
        """The trade that closed last at or before trade j opened (j itself excluded)."""
        k = bisect_right(self.close_times, self.trades[j].open_time)
        while k > 0:
            i = self.by_close[k - 1]
            if i != j:
                return i
            k -= 1
        return None

    def next_open(self, i: int) -> int | None:
        """The first trade opened at or after trade i closed."""
        k = bisect_left(self.open_times, self.trades[i].close_time)
        while k < len(self.trades) and k == i:
            k += 1
        return k if k < len(self.trades) else None

    def streak_at(self, j: int, losing: bool = True) -> int:
        """Consecutive losses (or wins) among the trades closed by trade j's entry."""
        k = bisect_right(self.close_times, self.trades[j].open_time)
        count = 0
        for i in reversed(self.by_close[:k]):
            if i == j:
                continue
            net = self.trades[i].net_pnl
            if (net < 0) if losing else (net > 0):
                count += 1
            else:
                break
        return count


def size_after_loss(x: Inputs) -> Feature:
    seq = Sequence(x.trades)
    after_loss, after_win = [], []
    for j, t in enumerate(x.trades):
        i = seq.previous_close(j)
        if i is None:
            continue
        ratio = t.volume / x.trades[i].volume
        if x.trades[i].net_pnl < 0:
            after_loss.append(ratio)
        elif x.trades[i].net_pnl > 0:
            after_win.append(ratio)
    n = min(len(after_loss), len(after_win))
    if n < x.need:
        return x.few(n)
    return ok(median(after_loss) / median(after_win), len(after_loss) + len(after_win))


def reentry_gap_after_loss(x: Inputs) -> Feature:
    seq = Sequence(x.trades)
    after_loss, after_win = [], []
    for i, t in enumerate(x.trades):
        j = seq.next_open(i)
        if j is None:
            continue
        gap = (x.trades[j].open_time - t.close_time).total_seconds() / 60
        (after_loss if t.net_pnl < 0 else after_win if t.net_pnl > 0 else []).append(gap)
    n = min(len(after_loss), len(after_win))
    if n < x.need:
        return x.few(n)
    if median(after_win) == 0:
        return na("the median gap after a win is zero", n)
    return ok(median(after_loss) / median(after_win), len(after_loss) + len(after_win))


def martingale_index(x: Inputs) -> Feature:
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    seq = Sequence(x.trades)
    streaks = [float(seq.streak_at(j)) for j in range(len(x.trades))]
    volumes = [t.volume for t in x.trades]
    if len(set(streaks)) < 2:
        return na("no losing trade before another entry", len(x.trades))
    if len(set(volumes)) < 2:
        return ok(0.0, len(x.trades), "every trade has the same volume: sizes ignore streaks")
    return ok(spearman(streaks, volumes), len(x.trades))


def _streak_triggers(trades: tuple[Trade, ...], length: int, losing: bool) -> list[datetime]:
    """Close times at which a run of ``length`` consecutive losses (or wins) completes."""
    run, found = 0, []
    for t in sorted(trades, key=lambda t: (t.close_time, t.trade_id)):
        if (t.net_pnl < 0) if losing else (t.net_pnl > 0):
            run += 1
            if run == length:
                found.append(t.close_time)
        else:
            run = 0
    return found


def _after_streak(x: Inputs, losing: bool) -> Feature:
    length = x.settings["streak_length"]
    window = timedelta(hours=x.settings["streak_window_hours"])
    triggers = _streak_triggers(x.trades, length, losing)
    kind = "losses" if losing else "wins"
    if not triggers:
        return na(f"no run of {length}+ consecutive {kind}")
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    opens = [t.open_time for t in x.trades]

    def entries(start: datetime) -> list[Trade]:
        return list(x.trades[bisect_left(opens, start) : bisect_left(opens, start + window)])

    baseline = fmean(len(entries(t.close_time)) for t in x.trades)
    if baseline == 0:
        return na("no trade is ever opened within the window after a close", len(triggers))
    post = [entries(when) for when in triggers]
    rate_ratio = fmean(len(p) for p in post) / baseline
    volumes = [t.volume for p in post for t in p]
    size_ratio = fmean(volumes) / fmean(t.volume for t in x.trades) if volumes else 1.0
    return ok(rate_ratio * size_ratio, len(triggers))


def tilt_score(x: Inputs) -> Feature:
    return _after_streak(x, losing=True)


def overconfidence(x: Inputs) -> Feature:
    return _after_streak(x, losing=False)


def _soon_after_loss(x: Inputs) -> list[bool]:
    """For each trade: whether it opened within the window after a losing close (the last close
    known at its entry)."""
    seq, window = Sequence(x.trades), timedelta(minutes=x.settings["after_loss_minutes"])
    flags = []
    for j, t in enumerate(x.trades):
        i = seq.previous_close(j)
        flags.append(
            i is not None
            and x.trades[i].net_pnl < 0
            and t.open_time - x.trades[i].close_time <= window
        )
    return flags


def pnl_after_loss(x: Inputs) -> Feature:
    flags, rs = _soon_after_loss(x), x.derived.r
    after = [r for r, f in zip(rs, flags, strict=True) if f and r is not None]
    others = [r for r, f in zip(rs, flags, strict=True) if not f and r is not None]
    n = min(len(after), len(others))
    if n < x.need:
        return x.few(n)
    return ok(fmean(after) - fmean(others), len(after) + len(others))


def same_side_reentry(x: Inputs) -> Feature:
    seq, window = Sequence(x.trades), timedelta(minutes=x.settings["after_loss_minutes"])
    same = []
    for i, t in enumerate(x.trades):
        j = seq.next_open(i)
        if t.net_pnl >= 0 or j is None:
            continue
        if x.trades[j].open_time - t.close_time <= window:
            same.append(x.trades[j].side == t.side)
    return ok(sum(same) / len(same), len(same)) if len(same) >= x.need else x.few(len(same))


# --- entry quality (guide 4.4; needs prices) ------------------------------------------------


def _priced(x: Inputs) -> list[tuple[Trade, PriceFacts]] | Feature:
    found = [(t, x.facts[t.trade_id]) for t in x.trades if t.trade_id in x.facts]
    found = [(t, f) for t, f in found if f.covered]
    if not found:
        return na(x.price_reason or "no prices for the period")
    return found


def _unit(t: Trade, f: PriceFacts) -> float | None:
    """R units: the stop distance at entry; ATR(14, H1) for a trade without a known stop."""
    if t.stop_at_entry is True:
        return abs(t.entry_price - t.sl_initial)
    return f.atr


def _excursion(x: Inputs, adverse: bool) -> Feature:
    priced = _priced(x)
    if isinstance(priced, Feature):
        return priced
    values = []
    for t, f in priced:
        unit = _unit(t, f)
        if unit:
            values.append((f.adverse if adverse else f.favourable) / unit)
    if len(values) < x.need:
        return x.few(len(values))
    return ok(median(values), len(values))


def mae_r(x: Inputs) -> Feature:
    return _excursion(x, adverse=True)


def mfe_r(x: Inputs) -> Feature:
    return _excursion(x, adverse=False)


def entry_efficiency(x: Inputs) -> Feature:
    priced = _priced(x)
    if isinstance(priced, Feature):
        return priced
    values = [
        f.favourable / (f.favourable + f.adverse) for _, f in priced if f.favourable + f.adverse > 0
    ]
    return ok(median(values), len(values)) if len(values) >= x.need else x.few(len(values))


def exit_efficiency(x: Inputs) -> Feature:
    priced = _priced(x)
    if isinstance(priced, Feature):
        return priced
    values = [
        min(1.0, max(0.0, t.direction * (t.exit_price - t.entry_price) / f.favourable))
        for t, f in priced
        if t.net_pnl > 0 and f.favourable > 0
    ]
    return ok(median(values), len(values)) if len(values) >= x.need else x.few(len(values))


def trend_alignment(x: Inputs) -> Feature:
    priced = _priced(x)
    if isinstance(priced, Feature):
        return priced
    aligned = [
        (f.slope > 0) == (t.side == "buy") for t, f in priced if f.slope is not None and f.slope
    ]
    if len(aligned) < x.need:
        return x.few(len(aligned))
    return ok(sum(aligned) / len(aligned), len(aligned))


def news_entry_rate(x: Inputs) -> Feature:
    calendar = x.calendar
    if calendar is None:
        return na(NO_CALENDAR)
    timed = [t for t in x.trades if t.open_utc is not None]
    if not timed:
        return na(NO_UTC)
    covered = [t for t in timed if calendar.covers(t.open_utc)]
    if len(covered) < x.need:
        if not covered:
            start, end = calendar.coverage_from.isoformat(), calendar.coverage_to.isoformat()
            return na(BEFORE_CALENDAR.format(start=start, end=end))
        return x.few(len(covered))
    minutes, importance = x.settings["news_window_minutes"], x.settings["news_importance"]
    series = set(x.settings["news_series"])
    near = sum(
        any(e.code in series for e in calendar.near(t.open_utc, minutes, importance=importance))
        for t in covered
    )
    note = None
    if len(covered) < len(x.trades):
        note = f"{len(x.trades) - len(covered)} trades outside the calendar or clock left out"
    return ok(near / len(covered), len(covered), note)


def spread_cost_r(x: Inputs) -> Feature:
    """Median of (reference spread x volume x contract + |commission|) / (risk_i or proxy). The
    reference spread is one constant of the score configuration (v2, A2), so the cost does not
    follow the export's recording of the spread and needs no candles."""
    if not x.history.money_from_prices:
        return na(NO_MONEY)
    spread = x.settings["reference_spread"]
    values = [
        (spread * t.volume * x.history.contract_size + abs(t.commission)) / risk
        for t, risk in zip(x.trades, x.derived.risk, strict=True)
        if risk
    ]
    return ok(median(values), len(values)) if len(values) >= x.need else x.few(len(values))


def chase_rate(x: Inputs) -> Feature:
    priced = _priced(x)
    if isinstance(priced, Feature):
        return priced
    multiple = x.settings["chase_atr_multiple"]
    judged = [
        t.direction * f.chase_move > multiple * f.atr
        for t, f in priced
        if f.chase_move is not None and f.atr
    ]
    return (
        ok(sum(judged) / len(judged), len(judged)) if len(judged) >= x.need else x.few(len(judged))
    )


# --- performance and edge (guide 4.5) -------------------------------------------------------


def win_rate(x: Inputs) -> Feature:
    n = len(x.trades)
    return ok(len(_wins(x.trades)) / n, n) if n >= x.need else x.few(n)


def breakeven_wr(x: Inputs) -> Feature:
    wins, losses = _wins(x.trades), _losses(x.trades)
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    if not wins or not losses:
        return na("needs at least one winning and one losing trade", len(x.trades))
    avg_win, avg_loss = fmean(t.net_pnl for t in wins), abs(fmean(t.net_pnl for t in losses))
    return ok(avg_loss / (avg_win + avg_loss), len(x.trades))


def profit_factor(x: Inputs) -> Feature:
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    gross_loss = -sum(t.net_pnl for t in _losses(x.trades))
    if gross_loss == 0:
        return na("no losing trade: the ratio has no upper bound", len(x.trades))
    return ok(sum(t.net_pnl for t in _wins(x.trades)) / gross_loss, len(x.trades))


def _rs(x: Inputs) -> list[float]:
    return [r for r in x.derived.r if r is not None]


def expectancy_r(x: Inputs) -> Feature:
    rs = _rs(x)
    return ok(fmean(rs), len(rs)) if len(rs) >= x.need else x.few(len(rs))


def sharpe_trade(x: Inputs) -> Feature:
    rs = _rs(x)
    if len(rs) < x.need:
        return x.few(len(rs))
    spread = stdev(rs)
    if spread == 0:
        return na("every trade has the same R", len(rs))
    return ok(fmean(rs) / spread, len(rs))


def edge_pvalue(x: Inputs) -> Feature:
    """One-sided p-value of mean R > 0: weekly block bootstrap of the R values centred on zero
    (weeks by ISO week of entry on the history clock), fixed seed."""
    weeks: dict[tuple[int, int], list[float]] = {}
    for t, r in zip(x.trades, x.derived.r, strict=True):
        if r is not None:
            weeks.setdefault(t.open_time.isocalendar()[:2], []).append(r)
    n = sum(len(v) for v in weeks.values())
    if n < x.need:
        return x.few(n)
    if len(weeks) < x.settings["min_weeks"]:
        return na(f"too few trading weeks ({len(weeks)} of at least {x.settings['min_weeks']})", n)
    observed = sum(sum(v) for v in weeks.values()) / n
    blocks = [[r - observed for r in v] for _, v in sorted(weeks.items())]
    rng = random.Random(x.settings["bootstrap_seed"])
    iterations, at_least = x.settings["bootstrap_iterations"], 0
    for _ in range(iterations):
        total = count = 0
        for _ in blocks:
            block = blocks[int(rng.random() * len(blocks))]
            total += sum(block)
            count += len(block)
        at_least += total / count >= observed
    return ok((at_least + 1) / (iterations + 1), n)


def skill_vs_random(x: Inputs) -> Feature:
    """Percentile of the trader's net result among random-direction copies with the same
    entries, exits, volumes and costs (the fills' own prices), fixed seed."""
    h = x.history
    if not h.money_from_prices:
        return na(NO_MONEY)
    if len(x.trades) < x.need:
        return x.few(len(x.trades))
    moves = [(t.exit_price - t.entry_price) * t.volume * h.contract_size for t in x.trades]
    costs = [t.net_pnl - t.direction * m for t, m in zip(x.trades, moves, strict=True)]
    actual = sum(t.net_pnl for t in x.trades)
    fixed = sum(costs)
    rng = random.Random(x.settings["random_seed"])
    below = ties = 0
    copies = x.settings["random_traders"]
    for _ in range(copies):
        total = fixed + sum(m if rng.random() < 0.5 else -m for m in moves)
        if abs(total - actual) < 1e-9:
            ties += 1
        elif total < actual:
            below += 1
    return ok((below + 0.5 * ties) / copies, len(x.trades))


def return_concentration(x: Inputs) -> Feature:
    """Share of gross profit from the top 10% of winning trades (the count rounded up), v2 B7;
    unavailable with fewer than 20 winning trades."""
    wins = sorted((t.net_pnl for t in _wins(x.trades)), reverse=True)
    need = x.settings["min_winners"]
    if len(wins) < need:
        return na(f"too few winning trades ({len(wins)} of at least {need})", len(wins))
    top = math.ceil(x.settings["top_winner_share"] * len(wins))
    return ok(sum(wins[:top]) / sum(wins), len(wins), f"top {top} of {len(wins)} winners")


# --- strategy profile (guide 4.6; descriptive, never scored) ---------------------------------


def median_hold_minutes(x: Inputs) -> Feature:
    if not x.trades:
        return x.few(0)
    return ok(median(t.hold_minutes for t in x.trades), len(x.trades))


def style(x: Inputs) -> Feature:
    hold = median_hold_minutes(x)
    if hold.value is None:
        return hold
    s = x.settings
    tag = (
        "scalper"
        if hold.value < s["scalper_max_minutes"]
        else "intraday"
        if hold.value < s["intraday_max_minutes"]
        else "swing"
    )
    return ok(tag, hold.n)


SESSION_ORDER = ("asia", "london", "london_new_york_overlap", "new_york", "late")
UTC = ZoneInfo("UTC")


def _clock(text: str) -> time:
    return time.max if text == "24:00" else time.fromisoformat(text)


def _inside(when_utc: datetime, spec: dict) -> bool:
    """Whether a naive UTC moment falls in [start, end) on the session's local clock."""
    local = when_utc.replace(tzinfo=UTC).astimezone(ZoneInfo(spec["zone"])).time()
    return _clock(spec["start"]) <= local < _clock(spec["end"])


def session_of(when_utc: datetime, sessions: dict) -> str:
    """v2 (A4): London and New York hours on their own local clocks with daylight saving; both
    at once is the overlap; neither is "late" until New York midnight, else "asia"."""
    london = _inside(when_utc, sessions["london"])
    new_york = _inside(when_utc, sessions["new_york"])
    if london and new_york:
        return "london_new_york_overlap"
    if london:
        return "london"
    if new_york:
        return "new_york"
    return "late" if _inside(when_utc, sessions["late"]) else "asia"


def main_session(x: Inputs) -> Feature:
    timed = [t for t in x.trades if t.open_utc is not None]
    if not timed:
        return na(NO_UTC)
    counts = Counter(session_of(t.open_utc, x.settings["sessions"]) for t in timed)
    order = list(SESSION_ORDER)
    best = max(order, key=lambda name: (counts.get(name, 0), -order.index(name)))
    return ok(best, len(timed))


def long_share(x: Inputs) -> Feature:
    if not x.trades:
        return x.few(0)
    return ok(sum(t.side == "buy" for t in x.trades) / len(x.trades), len(x.trades))


def ea_share(x: Inputs) -> Feature:
    known = [t.source for t in x.trades if t.source is not None]
    if not known:
        return na("the history does not say which trades an expert advisor placed")
    return ok(known.count("ea") / len(known), len(known))


@dataclass(frozen=True)
class Spec:
    name: str
    axis: str  # one of AXES, or "profile"
    unit: str
    function: object


FEATURES: tuple[Spec, ...] = (
    Spec("no_sl_rate", "risk", "share", no_sl_rate),
    Spec("risk_pct_median", "risk", "share of balance", risk_pct_median),
    Spec("risk_pct_p95", "risk", "share of balance", risk_pct_p95),
    Spec("max_loss_pct", "risk", "share of balance", max_loss_pct),
    Spec("planned_rr_median", "risk", "ratio", planned_rr_median),
    Spec("realised_payoff", "risk", "ratio", realised_payoff),
    Spec("loss_beyond_sl_rate", "risk", "share", loss_beyond_sl_rate),
    Spec("max_drawdown", "risk", "share", max_drawdown),
    Spec("exposure_peak", "risk", "share of balance", exposure_peak),
    Spec("leverage_used_p95", "risk", "multiple of balance", leverage_used_p95),
    Spec("risk_cv", "discipline", "ratio", risk_cv),
    Spec("trades_per_day_mean", "discipline", "trades", trades_per_day_mean),
    Spec("trades_per_day_max", "discipline", "trades", trades_per_day_max),
    Spec("trades_per_day_cv", "discipline", "ratio", trades_per_day_cv),
    Spec("disposition_ratio", "discipline", "ratio", disposition_ratio),
    Spec("hour_entropy", "discipline", "0-1", hour_entropy),
    Spec("symbol_count", "discipline", "symbols", symbol_count),
    Spec("symbol_hhi", "discipline", "0-1", symbol_hhi),
    Spec("tp_hit_rate", "discipline", "share", tp_hit_rate),
    Spec("early_close_rate", "discipline", "share", early_close_rate),
    Spec("weekend_hold_rate", "discipline", "share", weekend_hold_rate),
    Spec("size_after_loss", "psychology", "ratio", size_after_loss),
    Spec("reentry_gap_after_loss", "psychology", "ratio", reentry_gap_after_loss),
    Spec("martingale_index", "psychology", "correlation", martingale_index),
    Spec("tilt_score", "psychology", "ratio", tilt_score),
    Spec("overconfidence", "psychology", "ratio", overconfidence),
    Spec("pnl_after_loss", "psychology", "R", pnl_after_loss),
    Spec("same_side_reentry", "psychology", "share", same_side_reentry),
    Spec("mae_r", "entry_quality", "R (ATR without a stop)", mae_r),
    Spec("mfe_r", "entry_quality", "R (ATR without a stop)", mfe_r),
    Spec("entry_efficiency", "entry_quality", "0-1", entry_efficiency),
    Spec("exit_efficiency", "entry_quality", "0-1", exit_efficiency),
    Spec("trend_alignment", "entry_quality", "share", trend_alignment),
    Spec("news_entry_rate", "entry_quality", "share", news_entry_rate),
    Spec("spread_cost_r", "entry_quality", "R", spread_cost_r),
    Spec("chase_rate", "entry_quality", "share", chase_rate),
    Spec("win_rate", "performance", "share", win_rate),
    Spec("breakeven_wr", "performance", "share", breakeven_wr),
    Spec("profit_factor", "performance", "ratio", profit_factor),
    Spec("expectancy_r", "performance", "R", expectancy_r),
    Spec("sharpe_trade", "performance", "ratio", sharpe_trade),
    Spec("edge_pvalue", "performance", "p-value", edge_pvalue),
    Spec("skill_vs_random", "performance", "percentile 0-1", skill_vs_random),
    Spec("return_concentration", "performance", "share", return_concentration),
    Spec("median_hold_minutes", "profile", "minutes", median_hold_minutes),
    Spec("style", "profile", "tag", style),
    Spec("main_session", "profile", "tag", main_session),
    Spec("long_share", "profile", "share", long_share),
    Spec("ea_share", "profile", "share", ea_share),
)


def compute_features(x: Inputs) -> dict[str, Feature]:
    return {spec.name: spec.function(x) for spec in FEATURES}
