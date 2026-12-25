"""Set the v1.2 skill centres on a TRAINING pilot (step E3a2, B1).

    python -m tools.trader_synth.skill_pilot [--processes N]

For every archetype, ``pilot_traders_per_archetype`` pure training traders (their own seed,
``[skill] pilot_seed``, never a dataset seed) are simulated at every centre of the grid with common
random numbers (the same traders, only the centre moves). Each trader's history expectancy is the
engine's own R (``app.trader.engine.derive``: net P&L / stop risk, or the engine's proxy). The
chosen centre is the one whose pilot median lies inside the archetype's target range, nearest to
its midpoint; if none does, the nearest to the range. Only aggregates are written (private folder
and stdout); the chosen centres then go into generator_v1_2.toml before it is hashed.
"""

import argparse
import copy
import json
import os
import sys
from datetime import date
from multiprocessing import Pool

import numpy as np

from app.trader.engine.derive import derive
from tools.trader_synth import build_dataset as bd
from tools.trader_synth.generator import (
    GENERATOR_V12_PATH,
    PREREG_PATH,
    TRENDS,
    VOLS,
    Spec,
    load_toml,
    simulate,
    split_years,
    to_history,
)

GRID = [round(-0.5 + 0.1 * k, 1) for k in range(12)]  # -0.5 ... 0.6


def pilot_specs(gcfg: dict, prereg: dict) -> list[Spec]:
    sk = gcfg["skill"]
    s = prereg["splits"]["train"]
    years = split_years(date.fromisoformat(s["start"]), date.fromisoformat(s["end"]))
    targets = prereg["strata"]["history_targets"]
    cells = [(t, v) for t in TRENDS for v in VOLS]
    out = []
    for a_index, archetype in enumerate(prereg["counts"]["archetypes"]):
        for k in range(sk["pilot_traders_per_archetype"]):
            out.append(
                Spec(
                    split="train",
                    index=a_index * 1000 + k,
                    trader_id=f"pilot-{archetype}-{k:02d}",
                    kind="pure",
                    first=archetype,
                    second=None,
                    target=targets[k % len(targets)],
                    year=years[(k * 3) % len(years)],
                    regime=cells[k % len(cells)],
                    seed=int(sk["pilot_seed"]),
                )
            )
    return out


def expectancy(spec: Spec, centre: float) -> float | None:
    g = copy.deepcopy(bd.CTX["gcfg"])
    g["skill"]["centre"][spec.first] = centre
    market = bd.CTX["markets"]["train"]
    result = simulate(spec, g, bd.CTX["prereg"], market)
    history = to_history(result, market.prices, g)
    atr = {}
    for raw in result.history:
        value = market.prices.atr_at(int(raw["open_minute"]))
        if value is not None:
            atr[raw["trade_id"]] = value
    rs = [r for r in derive(history, atr, bd.CTX["engine"].features).r if r is not None]
    return float(np.mean(rs)) if rs else None


def job(args: tuple[Spec, float]) -> tuple[str, float, float | None]:
    spec, centre = args
    return spec.first, centre, expectancy(spec, centre)


def choose(medians: dict[float, float], target: list[float]) -> float:
    lo, hi = target
    mid = (lo + hi) / 2
    inside = [c for c, m in medians.items() if lo <= m <= hi]
    if inside:
        return min(inside, key=lambda c: (abs(medians[c] - mid), abs(c)))
    return min(medians, key=lambda c: (max(lo - medians[c], medians[c] - hi), abs(c)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--processes", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    private = bd.private_dir()
    gcfg, _ = load_toml(GENERATOR_V12_PATH)
    prereg, _ = load_toml(PREREG_PATH)  # the E3a splits, strata and archetypes (unchanged)
    thresholds = bd.thresholds_for(private, prereg)
    window = 20
    trailing = bd.trailing_thresholds_from(private, prereg, window)
    specs = pilot_specs(gcfg, prereg)
    jobs = [(s, c) for s in specs for c in GRID]
    setup = (str(private), thresholds, str(GENERATOR_V12_PATH), str(PREREG_PATH), trailing)
    with Pool(args.processes, initializer=bd.init_worker, initargs=setup) as pool:
        rows = list(pool.imap(job, jobs, chunksize=8))
    report: dict = {"grid": GRID, "seed": gcfg["skill"]["pilot_seed"], "archetypes": {}}
    for archetype in prereg["counts"]["archetypes"]:
        medians, positive = {}, {}
        for c in GRID:
            vals = [e for a, cc, e in rows if a == archetype and cc == c and e is not None]
            medians[c] = float(np.median(vals))
            positive[c] = float(np.mean([v > 0 for v in vals]))
        target = gcfg["skill"]["edge_target_r"][archetype]
        chosen = choose(medians, target)
        report["archetypes"][archetype] = {
            "target_r": target,
            "chosen_centre": chosen,
            "median_r_at_chosen": round(medians[chosen], 4),
            "positive_share_at_chosen": round(positive[chosen], 3),
            "median_r_by_centre": {str(c): round(m, 4) for c, m in medians.items()},
            "positive_share_by_centre": {str(c): round(v, 3) for c, v in positive.items()},
        }
    out = private / "synthetic" / "e3a2_skill_pilot.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
