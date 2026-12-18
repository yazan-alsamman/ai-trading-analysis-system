"""Build the versioned feature dataset (DEV + VAL only), aligned 1:1 with labels_v1 decisions.

Output: gold_ai/datasets/features_v1/
  features.parquet   one row per decision `g` (same order as labels_v1/decisions.parquet),
                     BUY view; the SELL view is registry.mirror(features)
  manifest.json      hashes of sources and configs, code commit, labels_v1 commit, feature names
Run: python -m gold_ai.features.build
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import decision_grid, prepare_bars
from ..registry import git_commit, log_run, sha256_file
from ..settings import CONFIG, DRIVERS_ROOT, M1_PATH, NEWS_PATH, PKG
from .cross import SYMBOLS, cross_features
from .gold import gold_features
from .registry import NAMES, VERSION

OUT = PKG / "datasets" / VERSION
LABELS = PKG / "datasets" / "labels_v1"


def compute(b: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    F = pd.concat([gold_features(b, g), cross_features(b, g)], axis=1)
    missing, extra = set(NAMES) - set(F.columns), set(F.columns) - set(NAMES)
    if missing or extra:
        raise RuntimeError(f"registry mismatch: missing={sorted(missing)} extra={sorted(extra)}")
    return F[NAMES]


def main() -> None:
    t0 = time.time()
    log_run("BUILD_" + VERSION, "started")
    b = prepare_bars(load_m1())                      # guarded: DEV + VAL only
    g = decision_grid(b)
    dec = pd.read_parquet(LABELS / "decisions.parquet", columns=["g", "i", "j", "t_dec"])
    if len(dec) != len(g) or not (dec["i"].to_numpy() == g["i"].to_numpy()).all():
        raise RuntimeError("decision grid differs from labels_v1: rebuild labels first")
    F = compute(b, g)
    F.insert(0, "g", dec["g"].to_numpy())
    OUT.mkdir(parents=True, exist_ok=True)
    F.to_parquet(OUT / "features.parquet", index=False)
    lab_man = json.loads((LABELS / "manifest.json").read_text(encoding="utf-8"))
    drv = {s: {sub: sha256_file(p) for sub in ("processed/drivers", "lockbox/drivers")
               if (p := DRIVERS_ROOT / sub / f"{s}_M1.parquet").exists()} for s in SYMBOLS.values()}
    manifest = {
        "version": VERSION, "built_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "commit": git_commit(), "labels_version": lab_man["version"], "labels_commit": lab_man["commit"],
        "sources": {"m1": sha256_file(M1_PATH), "news": sha256_file(NEWS_PATH), "drivers": drv},
        "configs": {f: sha256_file(CONFIG / f) for f in ("periods.yaml", "costs.yaml", "news.yaml")},
        "rows": len(F), "features": NAMES,
        "nan_pct": {k: round(float(v), 3) for k, v in (F[NAMES].isna().mean() * 100).items()},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log_run("BUILD_" + VERSION, "ok", rows=len(F), n_features=len(NAMES), seconds=round(time.time() - t0))
    print(f"{VERSION}: {len(F):,} rows x {len(NAMES)} features, commit {manifest['commit'][:12]}, "
          f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
