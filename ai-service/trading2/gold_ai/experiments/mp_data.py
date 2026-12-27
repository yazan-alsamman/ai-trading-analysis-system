"""Model on the pools (plan gold_ai/plans/MODEL_POOLS_PLAN.md), step 1: the candidate table with the fixed exit
(1.25 ATR banded stop + partial at the dynamic target) and the label. -> datasets/model_pools/cands.parquet"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import costs
from .cand_lab import entries_ok, load
from .cand_pool import LAB, X6, load_dip, load_named, load_pool
from .exit_lab import context, sim_dyn, stops_targets
from .zones_build import DATASETS

import os
VERSION = os.environ.get("MP_VERSION", "v1")           # v1 = plan MODEL_POOLS_PLAN.md, v1.1 = + COMPRESS
OUT = DATASETS / ("model_pools" if VERSION == "v1" else f"model_pools_{VERSION.replace('.', '')}")
PLAN_FILE = "MODEL_POOLS_PLAN.md" if VERSION == "v1" else f"MODEL_POOLS_PLAN_{VERSION}.md"
SUFFIX = "" if VERSION == "v1" else "_" + VERSION.replace(".", "")
STOP, TARGET = "atr125", "partial"
CLIP = (-1.5, 3.0)


def raw_candidates() -> pd.DataFrame:
    parts = [load_pool().assign(pool="POOL16"), load_dip().assign(pool="DIP8"), load_named(X6).assign(pool="X6")]
    r50 = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    cmp_ = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side"]).drop_duplicates()
    parts += [r50.assign(family="r50_retouch", pool="STRONG"), cmp_.assign(family="composite_macd", pool="STRONG")]
    if VERSION != "v1":
        com = pd.read_parquet(LAB / "n_compress.parquet", columns=["m", "side"]).drop_duplicates()
        parts.append(com.assign(family="compress", pool="STRONG"))
    c = pd.concat(parts, ignore_index=True)[["m", "side", "family", "pool"]]
    c["n_agree"] = c.groupby(["m", "side"])["family"].transform("size")
    return c.drop_duplicates(["m", "side"]).sort_values("m").reset_index(drop=True)   # family = first found


def build() -> pd.DataFrame:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    cand = raw_candidates()
    cand = cand[entries_ok(b, cand["m"].to_numpy())].reset_index(drop=True)
    risks, tg = stops_targets(b, cand, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    js = (cand["m"].to_numpy() + 1).astype(np.int64)
    r, why, mfe, xi = sim_dyn(o, h, l, spr, t, flat, js, cand["side"].to_numpy().astype(np.int64),
                              risks[STOP].astype(np.float64), tg[STOP][TARGET].astype(np.float64), 1, comm)
    cand = cand.assign(j=js, xi=xi, tday=b["tday"].to_numpy()[js], risk=risks[STOP], tdist=tg[STOP][TARGET],
                       cost=spr[js] + comm, r=r, why=why, mfe=mfe)
    cand = cand.dropna(subset=["r"]).reset_index(drop=True)
    cand["label"] = cand["r"].clip(*CLIP)
    OUT.mkdir(parents=True, exist_ok=True)
    cand.to_parquet(OUT / "cands.parquet")
    return cand


if __name__ == "__main__":
    c = build()
    print(len(c), "candidates;", c.groupby("pool").size().to_dict())
    print("per day", round(len(c) / c["tday"].nunique(), 1), "| R", round(c["r"].mean(), 4),
          "| 2024+", round(c.loc[c["tday"] >= "2024-01-01", "r"].mean(), 4), "| n_agree>1", round((c["n_agree"] > 1).mean(), 3))
