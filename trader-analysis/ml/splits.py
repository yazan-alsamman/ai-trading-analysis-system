"""Periods, purging and embargo.

Periods are half-open UTC intervals ([start, end)); the configured end DATES are inclusive.

    train       entry in [train_start, train_end - E)         and entry + barrier <= train_end
    validation  entry in [validation_start + E, validation_end - E)
                                                              and entry + barrier <= validation_end
    test        entry >= test_start   (sealed; ml.lockbox)

E is the embargo (longest time barrier + longest feature look-back, at least one trading day).
The gap is therefore enforced on both sides of the validation period: the end of training, and
the start and the end of validation. Purging: a candidate whose label window (entry + its own
time barrier) crosses the end of its period is dropped from that (the earlier) period.

A candidate's period depends on its entry time and its horizon only, never on its side, and a
long and a short candidate of one timestamp are decided together with the longer barrier of the
two, so a pair is never split.
"""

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


def assign(entry_ts, barrier, config: ModelConfig) -> np.ndarray:
    """The period code of each candidate. ``entry_ts``: datetimes (naive UTC); ``barrier``: the
    candidate's time barrier (timedelta, or an array of them) — see the module doc."""
    t = np.asarray(entry_ts, dtype="datetime64[s]")
    barrier = np.asarray(barrier, dtype="timedelta64[s]")
    end = t + barrier
    gap = np.timedelta64(int(config.embargo.total_seconds()), "s")
    train_start, train_end = _m(config.train_start), _m(config.train_end)
    val_start, val_end = _m(config.validation_start), _m(config.validation_end)
    test_start = _m(config.test_start)

    out = np.full(t.shape, OUTSIDE, dtype=np.int8)
    in_train = (t >= train_start) & (t < train_end)
    out[in_train & (t >= train_end - gap)] = EMBARGO
    out[in_train & (t < train_end - gap) & (end > train_end)] = PURGED
    out[in_train & (t < train_end - gap) & (end <= train_end)] = TRAIN

    in_val = (t >= val_start) & (t < val_end)
    edge = (t < val_start + gap) | (t >= val_end - gap)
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
