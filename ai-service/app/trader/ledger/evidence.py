"""Evidence levels (Phase 1 definitions). Every value the ledger produces carries one."""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    """Ordered from strongest to weakest."""

    C = 1  # Confirmed: a primary record that passed reconciliation
    P = 2  # Reported: a primary record, not yet cross-checked
    D = 3  # Derived: a deterministic formula over C/P
    R = 4  # Reconstructed from market data matched by time
    E = 5  # Estimated: an approximation of a value never observed
    I = 6  # noqa: E741 (the design's letter): inferred by a heuristic
    S = 7  # Self-declared
    U = 8  # Unknown (missing)


def weakest(*levels: Level) -> Level:
    return max(levels)


def derived(*inputs: Level) -> Level:
    """A formula's result: D at best, and never stronger than its weakest input."""
    return weakest(Level.D, *inputs)


@dataclass(frozen=True)
class Value:
    value: float | None
    level: Level


UNKNOWN = Value(None, Level.U)
