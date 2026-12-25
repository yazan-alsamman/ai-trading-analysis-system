"""Behaviour detectors (guide Section 5, decision 71). Features give averages; a detector finds
episodes and names the trades. Each returns a flag, a strength in [0, 1], an episode count and the
trade ids; a detector that cannot run says why (flag, strength and episodes are then None).

Settings: the config's [detectors] table. Definitions: docs/trader/features.md, "Detectors".
``structure_version = 3`` in that table (score_v3, step E3b) selects the v3 martingale chain and
the rate-based no-stop detector; without it the v2 structures run (score_v1, score_v2).
"""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.trader.engine.derive import Derived
from app.trader.engine.features import Sequence, _open_sets
from app.trader.engine.history import Trade
from app.trader.engine.stats import median


@dataclass(frozen=True)
class Detection:
    flag: bool | None
    strength: float | None
    episodes: int | None
    trade_ids: tuple[str, ...] = ()
    reason: str | None = None  # why it could not run
    mode: str | None = None  # how it ran, when there is more than one way ("proxy")
    details: dict = field(default_factory=dict)


def not_run(reason: str) -> Detection:
    return Detection(None, None, None, (), reason)


def clip01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _ids(trades: tuple[Trade, ...], indexes) -> tuple[str, ...]:
    return tuple(trades[i].trade_id for i in sorted(set(indexes)))


def _by_episodes(episodes: int, s: dict) -> float:
    return clip01(episodes / s["full_strength_episodes"])


def revenge(d: Derived, s: dict) -> Detection:
    """Guide 5.1. After a losing trade L, the next trade opened within 15 minutes of L's close
    with at least 1.3 x L's risk (the volume when a risk is unknown) or in the same direction
    (gold only: the same symbol always). The baseline is the same test after winning trades."""
    trades, seq = d.trades, Sequence(d.trades)
    gap_limit = timedelta(minutes=s["revenge_gap_minutes"])
    multiple = s["revenge_risk_multiple"]

    def matches(i: int) -> int | None:
        j = seq.next_open(i)
        if j is None or trades[j].open_time - trades[i].close_time > gap_limit:
            return None
        if d.risk[i] and d.risk[j]:
            bigger = d.risk[j] >= multiple * d.risk[i]
        else:
            bigger = trades[j].volume >= multiple * trades[i].volume
        return j if bigger or trades[j].side == trades[i].side else None

    losses = [i for i, t in enumerate(trades) if t.net_pnl < 0]
    wins = [i for i, t in enumerate(trades) if t.net_pnl > 0]
    if not losses or not wins:
        return not_run("needs at least one losing and one winning trade")
    pairs = [(i, j) for i in losses if (j := matches(i)) is not None]
    baseline = sum(matches(i) is not None for i in wins) / len(wins)
    rate = len(pairs) / len(losses)
    strength = clip01((rate - baseline) / s["revenge_strength_scale"])
    revenge_rs = [d.r[j] for _, j in pairs if d.r[j] is not None]
    normal = [r for r in d.r if r is not None]
    cost = None
    if revenge_rs and normal:
        cost = sum(revenge_rs) - len(revenge_rs) * (sum(normal) / len(normal))
    flag = strength >= s["flag_min_strength"] and len(pairs) >= s["flag_min_episodes"]
    return Detection(
        flag,
        strength,
        len(pairs),
        _ids(trades, [k for pair in pairs for k in pair]),
        details={"rate": rate, "baseline_rate": baseline, "cost_r": cost},
    )


def losing_streaks(trades: tuple[Trade, ...], seq: Sequence) -> list[list[int]]:
    """Runs of consecutive losing trades in close order (trade indexes); a result of exactly 0
    ends a run."""
    runs: list[list[int]] = []
    current: list[int] = []
    for i in seq.by_close:
        if trades[i].net_pnl < 0:
            current.append(i)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def _streak_first(j: int, trades: tuple[Trade, ...], seq: Sequence, position: dict) -> int:
    """The first loss of the losing streak that trade j was opened in."""
    k = position[seq.previous_close(j)]
    while k > 0 and trades[seq.by_close[k - 1]].net_pnl < 0:
        k -= 1
    return seq.by_close[k]


def martingale_chain(d: Derived, s: dict) -> Detection:
    """Guide 5.2, v3 structure (E3b, A2): a geometric chain. Walking the entries in order, a trade
    opened during a losing streak is an escalation when its volume is at least m x the volume of
    the losing trade that closed last before it. An episode is a losing streak holding a run of
    at least s consecutive escalations (an entry of the streak that is not an escalation ends the
    run). The flag needs at least E episodes AND an escalation rate (episodes / losing streaks of
    at least s losses) of at least r; with no such streak there is no rate and no flag. v2's
    condition "also >= m x the history's median volume" is gone: it hid the doubling trader
    0.5 -> 1 -> 2 -> 4 lots."""
    trades, seq = d.trades, Sequence(d.trades)
    multiple, need = s["martingale_volume_multiple"], s["martingale_min_steps"]
    position = {i: k for k, i in enumerate(seq.by_close)}
    run: dict[int, list[int]] = defaultdict(list)  # streak's first loss -> current run (pairs)
    found: dict[int, set[int]] = {}  # streak's first loss -> trades of its qualifying runs
    for j, t in enumerate(trades):
        if seq.streak_at(j) == 0:
            continue
        last_loss = seq.previous_close(j)
        first = _streak_first(j, trades, seq, position)
        if t.volume >= multiple * trades[last_loss].volume:
            run[first] += [last_loss, j]
            if len(run[first]) // 2 >= need:
                found.setdefault(first, set()).update(run[first])
        else:
            run[first] = []
    episodes = len(found)
    long_streaks = sum(len(r) >= need for r in losing_streaks(trades, seq))
    rate = episodes / long_streaks if long_streaks else None
    flag = (
        episodes >= s["martingale_min_episodes"]
        and rate is not None
        and rate >= s["martingale_min_escalation"]
    )
    ids = [i for members in found.values() for i in members]
    return Detection(
        flag,
        _by_episodes(episodes, s),
        episodes,
        _ids(trades, ids),
        details={"losing_streaks_s_plus": long_streaks, "escalation_rate": rate},
    )


def martingale(d: Derived, s: dict) -> Detection:
    """Guide 5.2, v2 structure (C1). Walking the entries in order, a trade opened during a losing
    streak is a step when its volume is at least m x the volume of the streak's last loss AND at
    least m x the history's median volume. A streak with at least s steps is an episode. The flag
    needs at least E episodes AND an escalation rate (episodes / losing streaks of 2 or more
    losses) of at least r; with no such streak there is no rate and no flag."""
    trades, seq = d.trades, Sequence(d.trades)
    multiple = s["martingale_volume_multiple"]
    floor = multiple * median([t.volume for t in trades])
    streaks: dict[int, list[int]] = defaultdict(list)  # streak's first loss -> stepped trades
    members: dict[int, set[int]] = defaultdict(set)
    position = {i: k for k, i in enumerate(seq.by_close)}
    for j, t in enumerate(trades):
        if seq.streak_at(j) == 0:
            continue
        last_loss = seq.previous_close(j)
        # walk back to the streak's first loss, to group steps by streak
        k = position[last_loss]
        while k > 0 and trades[seq.by_close[k - 1]].net_pnl < 0:
            k -= 1
        first = seq.by_close[k]
        if t.volume >= multiple * trades[last_loss].volume and t.volume >= floor:
            streaks[first].append(j)
            members[first].update({last_loss, j})
    episodes = [
        first for first, steps in streaks.items() if len(steps) >= s["martingale_min_steps"]
    ]
    long_streaks = sum(len(run) >= 2 for run in losing_streaks(trades, seq))
    rate = len(episodes) / long_streaks if long_streaks else None
    flag = (
        len(episodes) >= s["martingale_min_episodes"]
        and rate is not None
        and rate >= s["martingale_min_escalation"]
    )
    ids = [i for first in episodes for i in members[first] | {first}]
    return Detection(
        flag,
        _by_episodes(len(episodes), s),
        len(episodes),
        _ids(trades, ids),
        details={"losing_streaks_2_plus": long_streaks, "escalation_rate": rate},
    )


def _unprotected(group: set[int], d: Derived, s: dict, typical: float | None) -> bool:
    """Averaging down without protection (v2, C2): at least ``grid_min_unprotected`` positions
    without an initial stop (known to have none; unknown is not none), or the group's combined
    initial-stop risk above ``grid_risk_multiple`` x the history's median per-trade risk."""
    trades = d.trades
    bare = sum(trades[i].stop_at_entry is False for i in group)
    if bare >= s["grid_min_unprotected"]:
        return True
    if typical is None:
        return False
    combined = sum(d.stop_risk[i] or 0.0 for i in group)
    return combined > s["grid_risk_multiple"] * typical


def grid(d: Derived, s: dict) -> Detection:
    """Guide 5.2, v2 structure (C2). At an entry, 3+ positions of the same direction are open
    (the new one included) and each was opened at a worse price than the one before it (a buy
    lower, a sell higher); overlapping groups are merged. A merged group counts only when it
    averages down without protection (``_unprotected``): scaling in with stops inside normal
    risk is not grid. The flag needs at least G groups."""
    trades = d.trades
    need = s["grid_min_positions"]
    groups: list[set[int]] = []
    for j, open_now in _open_sets(trades):
        t = trades[j]
        same = sorted(i for i in open_now if trades[i].side == t.side)
        if len(same) < need:
            continue
        prices = [trades[i].entry_price for i in same]
        worse = all(t.direction * (b - a) < 0 for a, b in zip(prices, prices[1:], strict=False))
        if worse:
            if groups and groups[-1] & set(same):
                groups[-1] |= set(same)
            else:
                groups.append(set(same))
    known = [r for r in d.stop_risk if r]
    typical = median(known) if known else None
    found = [g for g in groups if _unprotected(g, d, s, typical)]
    ids = [i for g in found for i in g]
    return Detection(
        len(found) >= s["grid_min_groups"],
        _by_episodes(len(found), s),
        len(found),
        _ids(trades, ids),
        details={"averaging_groups": len(groups), "median_stop_risk": typical},
    )


@dataclass
class Burst:
    starts: list[datetime]  # the entries whose 2-hour window was a burst
    members: list[int]  # trade indexes, merged over overlapping windows


def bursts(d: Derived, s: dict) -> list[Burst]:
    """2-hour windows (starting at an entry) with more entries than 3 x the trader's median per
    2 hours (fixed 2-hour blocks of the history clock with at least one entry); overlapping
    windows merge into one burst."""
    trades = d.trades
    window = timedelta(hours=s["burst_window_hours"])
    hours = s["burst_window_hours"]
    blocks: dict[tuple, int] = defaultdict(int)
    for t in trades:
        blocks[(t.open_time.date(), t.open_time.hour // hours)] += 1
    counts = sorted(blocks.values())
    mid = len(counts) // 2
    usual = counts[mid] if len(counts) % 2 else (counts[mid - 1] + counts[mid]) / 2
    opens = [t.open_time for t in trades]
    found: list[Burst] = []
    for i, t in enumerate(trades):
        inside = list(range(i, bisect_left(opens, t.open_time + window)))
        if len(inside) <= s["burst_multiple"] * usual:
            continue
        if found and found[-1].members[-1] >= i:
            found[-1].starts.append(t.open_time)
            found[-1].members = sorted(set(found[-1].members) | set(inside))
        else:
            found.append(Burst([t.open_time], inside))
    return found


def overtrading(d: Derived, s: dict) -> Detection:
    found = bursts(d, s)
    inside = {i for burst in found for i in burst.members}
    strength = clip01(len(inside) / len(d.trades) / s["burst_full_share"])
    return Detection(
        bool(found),
        strength,
        len(found),
        _ids(d.trades, inside),
        details={"trades_in_bursts": len(inside)},
    )


def tilt(d: Derived, s: dict) -> Detection:
    """Guide 5.3. A burst that starts within 1 hour after the day's realised loss first exceeds
    2% of the balance at the day's first close (history-clock days)."""
    trades = d.trades
    if d.history.starting_balance is None:
        return not_run("the balance is unknown, so a daily loss share cannot be measured")
    by_day: dict = defaultdict(list)
    for i, t in enumerate(trades):
        by_day[t.close_time.date()].append(i)
    triggers = []
    for day in sorted(by_day):
        closes = sorted(by_day[day], key=lambda i: (trades[i].close_time, trades[i].trade_id))
        base = d.balance_before_close[closes[0]]
        if base is None or base <= 0:
            continue
        running = 0.0
        for i in closes:
            running += trades[i].net_pnl
            if running < -s["tilt_daily_loss"] * base:
                triggers.append(trades[i].close_time)
                break
    after = timedelta(hours=s["tilt_after_hours"])
    # a burst counts when one of its windows starts within the hour after a trigger
    episodes = [
        b.members
        for b in bursts(d, s)
        if any(w <= start <= w + after for w in triggers for start in b.starts)
    ]
    ids = [i for members in episodes for i in members]
    return Detection(
        bool(episodes),
        _by_episodes(len(episodes), s),
        len(episodes),
        _ids(trades, ids),
        details={"daily_loss_days": len(triggers)},
    )


def no_stop_share(d: Derived, s: dict) -> Detection:
    """Guide 5.4, v3 structure (E3b, A2): rate based. The flag needs the share of trades without
    an initial stop, among trades whose stop at entry is known (at least ``min_trades`` of them),
    to be at least q. Strength is that share; episodes are the trades without an initial stop. Two
    forgotten stops in 300 trades are not a no-stop behaviour. v2's measures stay as details."""
    trades = d.trades
    known = [i for i, t in enumerate(trades) if t.stop_at_entry is not None]
    if len(known) < s["min_trades"]:
        return not_run(f"fewer than {s['min_trades']} trades with a known stop at entry")
    bare = [i for i in known if trades[i].stop_at_entry is False]
    share = len(bare) / len(known)
    v2 = no_stop(d, s).details
    return Detection(
        share >= s["no_stop_min_share"],
        share,
        len(bare),
        _ids(trades, bare),
        details={"no_initial_stop_share": share, "known_at_entry": len(known), **v2},
    )


def no_stop(d: Derived, s: dict) -> Detection:
    """Guide 5.4: when stops disappear. Episodes are (a) trades without a stop opened right after
    a loss, counted when the no-stop rate after losses is above the overall rate, (b) days whose
    first trade has no stop while a later trade that day has one, (c) stops removed (set at
    entry, none at closing) on trades opened during a losing streak of 3+. Strength:
    clip((no-stop rate after a loss - overall no-stop rate) / 0.3, 0, 1)."""
    trades, seq = d.trades, Sequence(d.trades)
    known = [i for i, t in enumerate(trades) if t.had_stop is not None]
    if not known:
        return not_run("no trade's stop is known")
    overall = sum(trades[i].had_stop is False for i in known) / len(known)
    after_loss = [
        i for i in known if (p := seq.previous_close(i)) is not None and trades[p].net_pnl < 0
    ]
    rate_after = (
        sum(trades[i].had_stop is False for i in after_loss) / len(after_loss)
        if after_loss
        else 0.0
    )
    a = [i for i in after_loss if trades[i].had_stop is False] if rate_after > overall else []
    by_day: dict = defaultdict(list)
    for i in known:
        by_day[trades[i].open_time.date()].append(i)
    b_days = [
        ids
        for ids in by_day.values()
        if trades[ids[0]].had_stop is False and any(trades[i].had_stop for i in ids[1:])
    ]
    c = [
        i
        for i, t in enumerate(trades)
        if t.stop_at_entry is True and t.sl_final is None and seq.streak_at(i) >= 3
    ]
    episodes = len(a) + len(b_days) + len(c)
    strength = clip01((rate_after - overall) / s["no_stop_strength_scale"])
    flag = (strength >= s["flag_min_strength"] and episodes >= s["flag_min_episodes"]) or (
        len(b_days) + len(c) >= s["flag_min_episodes"]
    )
    ids = a + [ids[0] for ids in b_days] + c
    return Detection(
        flag,
        strength,
        episodes,
        _ids(trades, ids),
        details={
            "no_stop_rate": overall,
            "no_stop_rate_after_loss": rate_after if after_loss else None,
            "first_trade_days": len(b_days),
            "removed_in_streak": len(c),
        },
    )


def stop_moved_away(d: Derived, s: dict) -> Detection:
    """Guide 5.5. With the stop at entry known: losing trades whose stop at closing is further
    from the entry than the stop at entry, or removed. Without it: losing trades with R below
    -1.2 (loss_beyond_sl_rate), labelled a proxy."""
    trades = d.trades
    with_stop = [i for i, t in enumerate(trades) if t.stop_at_entry is True and t.net_pnl < 0]
    if with_stop:
        moved = [
            i
            for i in with_stop
            if trades[i].sl_final is None
            or abs(trades[i].sl_final - trades[i].entry_price)
            > abs(trades[i].sl_initial - trades[i].entry_price)
        ]
        share = len(moved) / len(with_stop)
        mode = "order_history"
        found = moved
    else:
        losers = [
            i
            for i, t in enumerate(trades)
            if t.net_pnl < 0 and t.sl_final is not None and d.history.money_from_prices
        ]
        if not losers:
            return not_run("no losing trade with a known stop")
        found = []
        for i in losers:
            distance = abs(trades[i].entry_price - trades[i].sl_final)
            risk = distance * d.history.contract_size * trades[i].volume
            if risk and trades[i].net_pnl / risk < s["loss_beyond_sl_r"]:
                found.append(i)
        share = len(found) / len(losers)
        mode = "proxy"
    strength = clip01(share / s["stop_moved_strength_share"])
    flag = bool(found) and strength >= s["flag_min_strength"]
    return Detection(
        flag, strength, len(found), _ids(trades, found), mode=mode, details={"share": share}
    )


DETECTORS = (
    ("revenge", revenge),
    ("martingale", martingale),
    ("grid", grid),
    ("overtrading", overtrading),
    ("tilt", tilt),
    ("no_stop", no_stop),
    ("stop_moved_away", stop_moved_away),
)


DETECTORS_V3 = tuple(
    (name, {"martingale": martingale_chain, "no_stop": no_stop_share}.get(name, function))
    for name, function in DETECTORS
)


def run_detectors(d: Derived, settings: dict, features_settings: dict) -> dict[str, Detection]:
    """``settings``: [detectors]; ``features_settings``: [features] (loss_beyond_sl_r)."""
    if len(d.trades) < settings["min_trades"]:
        reason = f"fewer than {settings['min_trades']} closed trades"
        return {name: not_run(reason) for name, _ in DETECTORS}
    s = {**settings, "loss_beyond_sl_r": features_settings["loss_beyond_sl_r"]}
    detectors = DETECTORS_V3 if settings.get("structure_version", 2) >= 3 else DETECTORS
    return {name: function(d, s) for name, function in detectors}
