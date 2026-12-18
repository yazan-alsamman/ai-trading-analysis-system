"""Periods, purging and embargo.

Periods are half-open UTC intervals ([start, end)); the configured end DATES are inclusive.

    train       entry in [train_start, train_end - E)         and entry + barrier <= train_end
    validation  entry in [validation_start + E, validation_end - E)
                                                              and entry + barrier <= validation_end
    test        entry >= test_start   (sealed; ml.lockbox)

E is the embargo, measured in OPEN-MARKET time (longest label window including the daily break +
one trading week = 124 trading hours): ``cutoffs`` turns it into the calendar instants around the
three boundaries with the gold schedule. The gap is enforced on both sides of the validation
period: the end of training, and the start and the end of validation. Purging: a candidate whose
label window (entry + its own time barrier) crosses the end of its period is dropped from that
(the earlier) period.

A candidate's period depends on its entry time and its horizon only, never on its side, and a
long and a short candidate of one timestamp are decided together with the longer barrier of the
two, so a pair is never split.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache

import numpy as np

from ml.config import ModelConfig

OUTSIDE = 0
TRAIN = 1
VALIDATION = 2
TEST = 3
PURGED = -1  # its label window crosses the end of its period
EMBARGO = -2  # inside the gap next to another period
NAMES = {
    OUTSIDE: "outside",
    TRAIN: "train",
    VALIDATION: "validation",
    TEST: "test",
    PURGED: "purged",
    EMBARGO: "embargo",
}


def _m(value) -> np.datetime64:
    return np.datetime64(value, "s")


@dataclass(frozen=True)
class Cutoffs:
    """The calendar instants of the embargo (naive UTC): entries in [train_embargo_from,
    train_end) are embargoed, so are [validation_start, validation_embargo_to) and
    [validation_embargo_from, validation_end)."""

    train_embargo_from: datetime
    validation_embargo_to: datetime
    validation_embargo_from: datetime


@cache
def _cutoffs(key: tuple, market_json: str) -> Cutoffs:
    import json

    from ml.data import integrity as it

    train_end, val_start, val_end, minutes = key
    market = json.loads(market_json)
    epoch = datetime(1970, 1, 1)
    first = int((val_start - timedelta(days=60) - epoch).total_seconds() // 60)
    last = int((val_end + timedelta(days=60) - epoch).total_seconds() // 60)
    grid = it.OpenMinutes(first, last, market)

    def at(moment: datetime) -> int:
        return int((moment - epoch).total_seconds() // 60) - grid.base

    def back(moment: datetime) -> datetime:
        target = grid.cum[at(moment)] - minutes
        index = int(np.searchsorted(grid.cum, target, side="left"))
        return epoch + timedelta(minutes=index + grid.base)

    def forward(moment: datetime) -> datetime:
        target = grid.cum[at(moment)] + minutes
        index = int(np.searchsorted(grid.cum, target, side="left"))
        return epoch + timedelta(minutes=index + grid.base)

    return Cutoffs(back(train_end), forward(val_start), back(val_end))


def cutoffs(config: ModelConfig) -> Cutoffs:
    """The embargo of ``config`` (trading time) as calendar instants around the boundaries."""
    import json

    key = (
        config.train_end,
        config.validation_start,
        config.validation_end,
        int(config.embargo.total_seconds() // 60),
    )
    return _cutoffs(key, json.dumps(config.market, sort_keys=True))


def assign(entry_ts, barrier, config: ModelConfig) -> np.ndarray:
    """The period code of each candidate. ``entry_ts``: datetimes (naive UTC); ``barrier``: the
    candidate's time barrier (timedelta, or an array of them) — see the module doc."""
    t = np.asarray(entry_ts, dtype="datetime64[s]")
    barrier = np.asarray(barrier, dtype="timedelta64[s]")
    end = t + barrier
    cut = cutoffs(config)
    train_cut, val_from, val_to = (
        _m(cut.train_embargo_from),
        _m(cut.validation_embargo_to),
        _m(cut.validation_embargo_from),
    )
    train_start, train_end = _m(config.train_start), _m(config.train_end)
    val_start, val_end = _m(config.validation_start), _m(config.validation_end)
    test_start = _m(config.test_start)

    out = np.full(t.shape, OUTSIDE, dtype=np.int8)
    in_train = (t >= train_start) & (t < train_end)
    out[in_train & (t >= train_cut)] = EMBARGO
    out[in_train & (t < train_cut) & (end > train_end)] = PURGED
    out[in_train & (t < train_cut) & (end <= train_end)] = TRAIN

    in_val = (t >= val_start) & (t < val_end)
    edge = (t < val_from) | (t >= val_to)
    out[in_val & edge] = EMBARGO
    out[in_val & ~edge & (end > val_end)] = PURGED
    out[in_val & ~edge & (end <= val_end)] = VALIDATION

    # between train_end and validation_start nothing lies if the dates are contiguous
    out[t >= test_start] = TEST
    gap_zone = (t >= train_end) & (t < val_start)
    out[gap_zone] = EMBARGO
    gap_zone = (t >= val_end) & (t < test_start)
    out[gap_zone] = EMBARGO
    return out


def assign_pairs(entry_ts, barrier_long, barrier_short, config: ModelConfig) -> np.ndarray:
    """The period of the long and the short candidate of each timestamp: one answer for both,
    decided with the longer of their barriers."""
    barrier = np.maximum(
        np.asarray(barrier_long, dtype="timedelta64[s]"),
        np.asarray(barrier_short, dtype="timedelta64[s]"),
    )
    return assign(entry_ts, barrier, config)


def name(code: int) -> str:
    return NAMES[int(code)]
