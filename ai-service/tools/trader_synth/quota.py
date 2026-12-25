"""Balanced selection by quota (step E3a2, B7).

About 1.6x the needed candidates of every group (an archetype, or a blend pair) are simulated;
``select`` then keeps exactly the pre-registered number of each group so that target length x
regime (4 x 6 cells) is as even as the period allows, with start years spread as evenly as possible.

The selection sees ONLY history-window information: a candidate is a dict with exactly the keys
in ``FIELDS``. ``select`` refuses any other key, so a label, the future window or a feature can
never reach it (tested).
"""

from collections import Counter

FIELDS = frozenset({"candidate", "group", "target", "regime", "year"})


def view(candidate: int, group: str, target: int, regime: str, year: int) -> dict:
    """The only form in which a candidate reaches ``select``."""
    return {
        "candidate": candidate,
        "group": group,
        "target": target,
        "regime": regime,
        "year": year,
    }


def select(candidates: list[dict], need: dict[str, int]) -> list[int]:
    """Candidate numbers kept, group by group. Greedy and deterministic: each step takes a cell
    (target, regime) with the fewest kept so far among cells that still have candidates (ties: the
    fewest kept of its target, then of its regime, then the cell's sort order), and inside it the
    candidate whose start year is the least kept so far in the group (ties: the lower candidate
    number)."""
    for c in candidates:
        if set(c) != FIELDS:
            raise ValueError(f"a candidate carries {sorted(set(c) - FIELDS)}: selection reads only "
                             f"{sorted(FIELDS)}")  # fmt: skip
    kept: list[int] = []
    for group in sorted(need):
        pool = sorted((c for c in candidates if c["group"] == group), key=lambda c: c["candidate"])
        if len(pool) < need[group]:
            raise ValueError(f"{group}: {len(pool)} candidates for {need[group]} places")
        cells: dict[tuple, list[dict]] = {}
        for c in pool:
            cells.setdefault((c["target"], c["regime"]), []).append(c)
        taken_cell: Counter = Counter()
        taken_target: Counter = Counter()
        taken_regime: Counter = Counter()
        taken_year: Counter = Counter()
        for _ in range(need[group]):
            open_cells = [k for k, v in cells.items() if v]
            cell = min(
                open_cells,
                key=lambda k: (taken_cell[k], taken_target[k[0]], taken_regime[k[1]], k),
            )
            choice = min(cells[cell], key=lambda c: (taken_year[c["year"]], c["candidate"]))
            cells[cell].remove(choice)
            taken_cell[cell] += 1
            taken_target[cell[0]] += 1
            taken_regime[cell[1]] += 1
            taken_year[choice["year"]] += 1
            kept.append(choice["candidate"])
    return sorted(kept)
