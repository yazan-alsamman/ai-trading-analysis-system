"""Shared loaders for experiments on labels_v1."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..periods import period_of
from ..settings import PKG

DS = PKG / "datasets" / "labels_v1"


def manifest() -> dict:
    return json.loads((DS / "manifest.json").read_text(encoding="utf-8"))


def decisions() -> pd.DataFrame:
    g = pd.read_parquet(DS / "decisions.parquet")
    g["period"] = period_of(pd.DatetimeIndex(g["t_dec"])).to_numpy()
    g["year"] = pd.DatetimeIndex(g["t_dec"]).year
    return g


def labels(H: int, g: pd.DataFrame | None = None, cols=None) -> pd.DataFrame:
    """Labels for horizon H joined with decision fields (period, year, tday, cost_r)."""
    lab = pd.read_parquet(DS / f"labels_H{H}.parquet", columns=cols)
    g = decisions() if g is None else g
    extra = g[["period", "year", "tday", "j", f"cost_r_{H}", f"d_{H}"]].rename(
        columns={f"cost_r_{H}": "cost_r", f"d_{H}": "d"})
    out = lab.join(extra, on="g")
    out["H"] = np.int16(H)
    return out
