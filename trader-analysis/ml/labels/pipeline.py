"""From a period's bars to labelled candidates (the engine; ``ml.labels.build`` writes files).

Every bar read goes through ``ml.data.access.BarStore`` (the lockbox). A period is read up to its
own end only, so a candidate near a boundary never causes a bar beyond it to be requested: its
period is decided from its timestamp and its longest calendar window BEFORE its path is looked at
(``ml.splits``).

Windows are measured in TRADING time: the next T open-market minutes from the entry. The path is
scanned on the compressed array of scheduled-open minutes, so the closed hour of the daily break
is skipped and the first bar after the reopen follows the last bar before it.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from ml import lockbox, splits
from ml.config import Horizon, ModelConfig
from ml.data import integrity as it
from ml.data.access import BarStore
from ml.labels import barriers
from ml.labels.series import Evaluation, Series, evaluate
from ml.labels.weights import uniqueness

EPOCH = np.datetime64("1970-01-01T00:00", "m")


def variants(config: ModelConfig) -> dict[str, tuple[float, float, bool]]:
    """name -> (profit barrier in R, spread scale, cost-inclusive). The first is the main label:
    cost-free, entry at the bid close, both directions on the bid path. The others are
    sensitivities: X = 2 cost-free, and the cost-inclusive label of step 3 at several spreads."""
    p = config.labels
    out = {"main": (p["profit_barrier_r"], 1.0, False)}
    out["x2"] = (p["sensitivity_profit_barrier_r"], 1.0, False)
    for scale in p["cost_spread_scales"]:
        out[f"cost_x{str(scale).replace('.', '').rstrip('0') or '0'}"] = (
            p["profit_barrier_r"],
            scale,
            True,
        )
    return out


def to_datetime(minutes: np.ndarray) -> np.ndarray:
    return EPOCH + minutes.astype("timedelta64[m]")


@dataclass
class Labelled:
    """The kept candidates of one horizon and period, both directions."""

    t: np.ndarray  # entry minute (UTC)
    direction: np.ndarray  # +1 long, -1 short
    r: np.ndarray
    spread_points: np.ndarray  # of the bar that closed at t (points of $0.01)
    entry: np.ndarray  # main entry price: the bid close
    ny_hour: np.ndarray
    outcome: dict[str, np.ndarray]  # per variant
    t_end: dict[str, np.ndarray]  # calendar minute at the END of the last bar used, per variant


def label_kept(s: Series, ev: Evaluation, horizon: Horizon, config: ModelConfig) -> Labelled:
    """Outcomes of the candidates that passed every exclusion, for both directions and every
    variant. Reads the path of the next T open-market minutes of each, in chunks."""
    p = config.labels
    keep = ev.kept
    t = ev.t[keep]
    barrier = int(horizon.barrier.total_seconds() // 60)
    index = t - s.base
    start = s.open_rank[index]  # position of t on the trading-time grid
    trading = {
        "hi": s.hi[s.open_idx],
        "lo": s.lo[s.open_idx],
        "sp": s.spread[s.open_idx],
    }
    grids = {k: np.lib.stride_tricks.sliding_window_view(v, barrier) for k, v in trading.items()}
    spec = variants(config)
    r, close, spread = ev.r[keep] * 1.0, ev.close[keep], ev.spread[keep]
    n = len(t)
    outcome = {d: {v: np.empty(n, np.int8) for v in spec} for d in (1, -1)}
    used = {d: {v: np.empty(n, np.int32) for v in spec} for d in (1, -1)}
    entry = {d: np.empty(n) for d in (1, -1)}
    step = max(1, p["chunk_elements"] // barrier)
    for a in range(0, n, step):
        sl = slice(a, a + step)
        high, low, sp = (grids[k][start[sl]] for k in ("hi", "lo", "sp"))
        # a kept window has no missing open minute except the one just before a closure (the
        # feed stops a minute early). No bar means no tick, so nothing can touch a barrier there:
        # NaN compares False below.
        for d in (1, -1):
            for name, (x, scale, costed) in spec.items():
                o, u, e = barriers.first_touch(
                    high, low, sp, close[sl], spread[sl], r[sl], d, x, scale, costed=costed
                )
                outcome[d][name][sl], used[d][name][sl] = o, u
                if name == "main":
                    entry[d][sl] = e
    both = np.concatenate
    tt = both([t, t])

    def calendar_end(u: np.ndarray) -> np.ndarray:
        # the minute after the last bar used (its close), on the calendar
        return s.open_idx[np.tile(start, 2) + u - 1] + s.base + 1

    return Labelled(
        t=tt,
        direction=both([np.ones(n, np.int8), -np.ones(n, np.int8)]),
        r=both([r, r]),
        spread_points=both([np.rint(spread * 100), np.rint(spread * 100)]).astype(np.int32),
        entry=both([entry[1], entry[-1]]),
        ny_hour=both([(s.ny_minute[index] // 60)] * 2).astype(np.int8),
        outcome={v: both([outcome[1][v], outcome[-1][v]]) for v in spec},
        t_end={v: calendar_end(both([used[1][v], used[-1][v]])) for v in spec},
    )


def weights(labelled: Labelled, grid: it.OpenMinutes) -> np.ndarray:
    """Average uniqueness on the trading-minute grid: a window's minutes are the OPEN minutes
    from t to t_end, so the skipped break counts for nothing."""
    rank_start = grid.cum[labelled.t - grid.base]
    rank_end = grid.cum[labelled.t_end["main"] - grid.base]
    main = labelled.outcome["main"]
    return uniqueness(rank_start, rank_end, main != barriers.AMBIGUOUS)


def guard_entries(entries, horizon: Horizon, config: ModelConfig) -> None:
    """Refuse candidates in or reaching the sealed period before anything is read. The longest
    calendar window (T plus the daily break) is used."""
    entries = np.asarray(entries, dtype="datetime64[s]")
    if entries.size:
        lockbox.guard_timestamps(entries, config=config)
        span = np.timedelta64(int(config.window_span(horizon).total_seconds()), "s")
        lockbox.guard(entries.min(), (entries.max() + span).astype(datetime), config=config)


def label_entries(
    store: BarStore, entry_times, horizon_name: str, config: ModelConfig | None = None
) -> tuple[Evaluation, Labelled]:
    """Label explicit entry times (naive UTC datetimes) of one horizon, through the lockbox.

    Raises ``LockboxSealedError`` if any entry is in the sealed period or its label window
    could reach it, before any bar is read."""
    config = config or store.config
    horizon = config.horizons[horizon_name]
    entries = np.asarray(entry_times, dtype="datetime64[s]")
    guard_entries(entries, horizon, config)
    pad = timedelta(days=config.labels["lookback_pad_days"])
    start = entries.min().astype(datetime) - pad
    end = entries.max().astype(datetime) + config.window_span(horizon) + timedelta(minutes=1)
    table = store.read(start, end, purpose="labels", include_unusable=True)
    s = Series.from_table(table, config)
    t = (entries.astype("datetime64[m]") - EPOCH).astype(np.int64)
    codes = splits.assign(entries, config.window_span(horizon), config)
    ev = evaluate(s, t, codes, horizon, config)
    return ev, label_kept(s, ev, horizon, config)
