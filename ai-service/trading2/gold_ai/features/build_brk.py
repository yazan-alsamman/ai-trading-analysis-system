"""Build features_brk_v1 (DEV + VAL only), aligned 1:1 with labels_v1 decisions.

Output: gold_ai/datasets/features_brk_v1/{features.parquet, manifest.json}
Run: python -m gold_ai.features.build_brk
"""
from __future__ import annotations

import json
import time

import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import decision_grid, prepare_bars
from ..registry import git_commit, log_run, sha256_file
from ..settings import M1_PATH, PKG
from .breaks import NAMES, VERSION, break_features

OUT = PKG / "datasets" / VERSION
LABELS = PKG / "datasets" / "labels_v1"


def main() -> None:
    t0 = time.time()
    log_run("BUILD_" + VERSION, "started", commit=git_commit())
    b = prepare_bars(load_m1())
    g = decision_grid(b)
    dec = pd.read_parquet(LABELS / "decisions.parquet", columns=["g", "i"])
    if len(dec) != len(g) or not (dec["i"].to_numpy() == g["i"].to_numpy()).all():
        raise RuntimeError("decision grid differs from labels_v1")
    F = break_features(b, g)
    F.insert(0, "g", dec["g"].to_numpy())
    OUT.mkdir(parents=True, exist_ok=True)
    F.to_parquet(OUT / "features.parquet", index=False)
    desc = F[NAMES].describe().T.round(3)
    manifest = {
        "version": VERSION, "built_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "commit": git_commit(), "sources": {"m1": sha256_file(M1_PATH)}, "rows": len(F), "features": NAMES,
        "nan_pct": {k: round(float(v), 3) for k, v in (F[NAMES].isna().mean() * 100).items()},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log_run("BUILD_" + VERSION, "ok", rows=len(F), seconds=round(time.time() - t0))
    print(desc.to_string())
    print(json.dumps(manifest["nan_pct"], indent=1))


if __name__ == "__main__":
    main()
