"""From a period's bars to labelled candidates (the engine; ``ml.labels.build`` writes files).

Every bar read goes through ``ml.data.access.BarStore`` (the lockbox). A period is read up to its
own end only, so a candidate near a boundary never causes a bar beyond it to be requested: its
period is decided from its timestamp and barrier BEFORE its path is looked at (``ml.splits``).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from ml import lockbox, splits
from ml.config import Horizon, ModelConfig
from ml.data.access import BarStore
from ml.labels import barriers
from ml.labels.series import Evaluation, Series, evaluate
from ml.labels.weights import uniqueness

EPOCH = np.datetime64("1970-01-01T00:00", "m")


def variants(config: ModelConfig) -> dict[str, tuple[float, float]]:
    p = config.labels
    out = {"main": (p["profit_barrier_r"], p["spread_scale"])}
    out["x2"] = (p["sensitivity_profit_barrier_r"], p["spread_scale"])
    for scale in p["sensitivity_spread_scales"]:
        out[f"s{str(scale).replace('.', '')}"] = (p["profit_barrier_r"], scale)
    return out


def to_datetime(minutes: np.ndarray) -> np.ndarray:
    return EPOCH + minutes.astype("timedelta64[m]")


@dataclass
class Labelled:
    """The kept candidates of one horizon and period, both directions."""

    t: np.ndarray  # entry minute (UTC)
    direction: np.ndarray  # +1 long, -1 short
    r: np.ndarray
    spread_points: np.ndarray
    entry: np.ndarray  # main entry price
    ny_hour: np.ndarray
    outcome: dict[str, np.ndarray]  # per variant
    t_end: dict[str, np.ndarray]  # minute of the end of the label window, per variant


def label_kept(s: Series, ev: Evaluation, horizon: Horizon, config: ModelConfig) -> Labelled:
    """Outcomes of the candidates that passed every exclusion, for both directions and every
    variant. Reads the path of [t, t + T) of each, in chunks."""
    p = config.labels
    keep = ev.kept
    t = ev.t[keep]
    barrier = int(horizon.barrier.total_seconds() // 60)
    index = t - s.base
    grids = {
        "hi": np.lib.stride_tricks.sliding_window_view(s.hi, barrier),
        "lo": np.lib.stride_tricks.sliding_window_view(s.lo, barrier),
        "sp": np.lib.stride_tricks.sliding_window_view(s.spread, barrier),
    }
    spec = variants(config)
    r, close, spread = ev.r[keep] * 1.0, ev.close[keep], ev.spread[keep]
    n = len(t)
    outcome = {d: {v: np.empty(n, np.int8) for v in spec} for d in (1, -1)}
    used = {d: {v: np.empty(n, np.int32) for v in spec} for d in (1, -1)}
    entry = {d: np.empty(n) for d in (1, -1)}
    step = max(1, p["chunk_elements"] // barrier)
    for a in range(0, n, step):
        sl = slice(a, a + step)
        high, low, sp = (grids[k][index[sl]] for k in ("hi", "lo", "sp"))
        # a kept window has no missing open minute except the one just before a closure (the
        # feed stops a minute early). No bar means no tick, so nothing can touch a barrier there:
        # NaN compares False below.
        for d in (1, -1):
            for name, (x, scale) in spec.items():
                o, u, e = barriers.first_touch(
                    high, low, sp, close[sl], spread[sl], r[sl], d, x, scale
                )
                outcome[d][name][sl], used[d][name][sl] = o, u
                if name == "main":
                    entry[d][sl] = e
    both = np.concatenate
    tt = both([t, t])
    return Labelled(
        t=tt,
        direction=both([np.ones(n, np.int8), -np.ones(n, np.int8)]),
        r=both([r, r]),
        spread_points=both([np.rint(spread * 100), np.rint(spread * 100)]).astype(np.int32),
        entry=both([entry[1], entry[-1]]),
        ny_hour=both([(s.ny_minute[index] // 60)] * 2).astype(np.int8),
        outcome={v: both([outcome[1][v], outcome[-1][v]]) for v in spec},
        t_end={v: tt + both([used[1][v], used[-1][v]]) for v in spec},
    )


def weights(labelled: Labelled) -> np.ndarray:
    main = labelled.outcome["main"]
    return uniqueness(labelled.t, labelled.t_end["main"], main != barriers.AMBIGUOUS)


def guard_entries(entries, horizon: Horizon, config: ModelConfig) -> None:
    """Refuse candidates in or reaching the sealed period before anything is read."""
    entries = np.asarray(entries, dtype="datetime64[s]")
    if entries.size:
        lockbox.guard_timestamps(entries, config=config)
        end = entries.max() + np.timedelta64(int(horizon.barrier.total_seconds()), "s")
        lockbox.guard(entries.min(), end.astype(datetime), config=config)


def label_entries(
    store: BarStore, entry_times, horizon_name: str, config: ModelConfig | None = None
) -> tuple[Evaluation, Labelled]:
    """Label explicit entry times (naive UTC datetimes) of one horizon, through the lockbox.

    Raises ``LockboxSealedError`` if any entry is in the sealed period or its label window
    reaches it, before any bar is read. The bars read are those from the look-back before the
    first entry to the end of the last label window."""
    config = config or store.config
    horizon = config.horizons[horizon_name]
    entries = np.asarray(entry_times, dtype="datetime64[s]")
    guard_entries(entries, horizon, config)
    pad = timedelta(days=config.labels["lookback_pad_days"])
    start = entries.min().astype(datetime) - pad
    end = entries.max().astype(datetime) + horizon.barrier + timedelta(minutes=1)
    table = store.read(start, end, purpose="labels", include_unusable=True)
    s = Series.from_table(table, config)
    t = (entries.astype("datetime64[m]") - EPOCH).astype(np.int64)
    ev = evaluate(s, t, splits.assign(entries, horizon.barrier, config), horizon, config)
    return ev, label_kept(s, ev, horizon, config)
