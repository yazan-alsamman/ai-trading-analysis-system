"""Build the versioned label dataset (DEV + VAL only). Plan: gold_ai/plans/E0_LABELING_PLAN.md.

Output: gold_ai/datasets/labels_v1/
  decisions.parquet    one row per decision (grid row id = `g`)
  labels_H{H}.parquet  one row per (eligible decision, side, m): net and gross outcomes
  manifest.json        hashes of sources, configs, plan and code commit
Run: python -m gold_ai.labeling.build
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..registry import git_commit, log_run, sha256_file, verify
from ..settings import CONFIG, M1_PATH, NEWS_PATH, PKG, costs
from .barriers import arrays, label
from .sampler import HORIZONS, MULTS, decision_grid, prepare_bars

VERSION = "labels_v1"
OUT = PKG / "datasets" / VERSION
PLAN = PKG / "plans" / "E0_LABELING_PLAN.md"


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("BUILD_" + VERSION, "started", plan=plan_sha[:12])
    OUT.mkdir(parents=True, exist_ok=True)
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    b = prepare_bars(load_m1())                      # guarded: DEV + VAL only
    g = decision_grid(b)
    g.insert(0, "g", np.arange(len(g), dtype=np.int32))
    tt = b.index
    g["ny_mod"] = b["ny_mod"].to_numpy()[g["j"]].astype(np.int16)
    g.to_parquet(OUT / "decisions.parquet")
    arr = arrays(b)
    counts = {}
    for H in HORIZONS:
        e = g[g[f"elig_{H}"]]
        n = len(e)
        js = np.tile(e["j"].to_numpy(), 2 * len(MULTS))
        gid = np.tile(e["g"].to_numpy(), 2 * len(MULTS))
        d = np.tile(e[f"d_{H}"].to_numpy(np.float64), 2 * len(MULTS))
        side = np.repeat(np.tile([1, -1], len(MULTS)), n)
        m = np.repeat(np.repeat(MULTS, 2), n)
        rn, why, k, mfe, mae, amb, fill = label(arr, js, side, d, m, H, comm)
        rg, whyg, kg, _, _, ambg, _ = label(arr, js, side, d, m, H, comm, gross=True)
        lab = pd.DataFrame({
            "g": gid, "side": side.astype(np.int8), "m": m.astype(np.float32),
            "r_net": rn.astype(np.float32), "r_gross": rg.astype(np.float32),
            "reason": why, "reason_gross": whyg, "k_exit": k, "k_exit_gross": kg,
            "mfe_r": mfe.astype(np.float32), "mae_r": mae.astype(np.float32),
            "ambig": amb, "ambig_gross": ambg, "fill": fill.astype(np.float64),
        })
        lab.to_parquet(OUT / f"labels_H{H}.parquet")
        counts[H] = len(lab)
        print(f"H={H}: {n:,} decisions -> {len(lab):,} labels  ({time.time() - t0:.0f}s)")
    manifest = {
        "version": VERSION, "built_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "commit": git_commit(), "plan_sha256": plan_sha,
        "sources": {"m1": sha256_file(M1_PATH), "news": sha256_file(NEWS_PATH)},
        "configs": {f: sha256_file(CONFIG / f) for f in ("periods.yaml", "costs.yaml", "news.yaml")},
        "range_utc": [str(tt[0]), str(tt[-1])], "decisions": len(g),
        "labels_per_H": counts, "horizons": list(HORIZONS), "mults": list(MULTS),
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log_run("BUILD_" + VERSION, "ok", decisions=len(g), labels=counts, seconds=round(time.time() - t0))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
