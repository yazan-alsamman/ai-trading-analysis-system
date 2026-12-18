"""Block resampling by trading day, for bootstrap intervals.

Trades on one day are not independent (one session, one mood, one market). The unit of a
bootstrap is therefore the whole report day: a draw picks days with replacement and keeps every
observation of a picked day together. Seeded callers get repeatable results.
"""

from collections.abc import Hashable, Sequence
from random import Random


class Blocks:
    def __init__(self, values: Sequence[float], days: Sequence[Hashable] | None = None) -> None:
        """``days`` is each value's day; None makes every value its own block (a plain bootstrap
        by observation)."""
        keys = list(range(len(values))) if days is None else list(days)
        grouped: dict[Hashable, list[float]] = {}
        for value, key in zip(values, keys, strict=True):
            grouped.setdefault(key, []).append(value)
        self.values = list(values)
        self.blocks = [grouped[key] for key in sorted(grouped)]
        self.days = len(self.blocks)

    @property
    def by_day(self) -> bool:
        """False when there are fewer than two days: one block cannot be resampled, so the
        draw falls back to single observations (and the caller says so)."""
        return self.days >= 2

    def sample(self, random: Random) -> list[float]:
        if self.by_day:
            return [v for block in random.choices(self.blocks, k=self.days) for v in block]
        return random.choices(self.values, k=len(self.values))
