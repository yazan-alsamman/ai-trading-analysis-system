"""Zones v2s: zones v2 with a truly structural stop (owner request 2026-12-11).

Identical to v2 (levels, zones, touch, 30-minute confirmation, target = next zone, costs, forced exit)
except: no minimum risk. The stop sits exactly beyond the wick / zone + 0.2 ATR_H1 buffer.
Bounce: beyond the far side of the zone and the touch wick. Break: beyond the near side of the zone.

Run: python -m gold_ai.experiments.zones_struct   -> gold_ai/datasets/zones_v2s/trades.parquet
then: python -m gold_ai.experiments.zones_model v2s
"""
from __future__ import annotations

import time

import numpy as np

from ..settings import costs
from .zones_build import CONFIGS, DATASETS, build

NAME = "v2s"
CFG = dict(CONFIGS["v2"], min_risk=0.0)


def main() -> None:
    t0 = time.time()
    out = DATASETS / f"zones_{NAME}"
    out.mkdir(parents=True, exist_ok=True)
    tr, b = build(CFG)
    bad = ~(tr["risk"] > 0)            # price already beyond the stop at entry: not a valid trade
    print(f"dropped {int(bad.sum())} trades with risk <= 0 (stop already crossed at the fill)")
    tr = tr[~bad].reset_index(drop=True)
    tr.to_parquet(out / "trades.parquet")
    c = costs()
    spr = b["spread_px"].to_numpy()[tr["j"].to_numpy()]
    cost_r = (spr + c["commission_lot_rt"] / c["contract_oz"]) / tr["risk"]
    ra = tr["risk"] / tr["atr"]
    print(f"{len(tr)} trades, {tr['k'].nunique()} touches, {time.time() - t0:.0f}s")
    print("risk in ATR_H1: p10 {:.2f}  median {:.2f}  p90 {:.2f}".format(*np.nanpercentile(ra, [10, 50, 90])))
    print("risk in $:      p10 {:.2f}  median {:.2f}  p90 {:.2f}".format(*np.nanpercentile(tr["risk"], [10, 50, 90])))
    print("cost in R:      p10 {:.3f} median {:.3f} p90 {:.3f}".format(*np.nanpercentile(cost_r, [10, 50, 90])))
    print("reward/risk median {:.2f}".format(np.nanmedian((tr["tgt"] - tr["fill"]).abs() / tr["risk"])))
    print(tr.groupby("kind").agg(n=("r", "size"), r=("r", "mean"), win=("why", lambda x: (x == 1).mean()),
                                 stop=("why", lambda x: (x == 0).mean())).round(3))


if __name__ == "__main__":
    main()
