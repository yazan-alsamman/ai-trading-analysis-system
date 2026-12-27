"""AMEND5 re-measure: within family-day rank IC of net30 vs r_e0 on A (2019-2023), v4 table vs the old v3 (buggy) table."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .unified_stage0 import DEST


def ic(T: pd.DataFrame, F: pd.DataFrame) -> pd.Series:
    X = pd.DataFrame({"fam": T["family"].to_numpy(), "day": T["t"].to_numpy(), "x": F["net30"].to_numpy(), "y": T["r_e0"].to_numpy()})
    X = X[(X["day"] >= "2019-01-01") & (X["day"] < "2024-01-01")].dropna()
    X["n"] = X.groupby(["fam", "day"])["y"].transform("size")
    X = X[X["n"] >= 5]
    X["rx"] = X.groupby(["fam", "day"])["x"].rank(); X["ry"] = X.groupby(["fam", "day"])["y"].rank()
    c = X.groupby(["fam", "day"])[["rx", "ry"]].corr().xs("rx", level=2)["ry"].dropna()
    by_year = c.groupby(pd.to_datetime(c.index.get_level_values("day")).year).mean()
    return pd.concat([pd.Series({"all_A": c.mean(), "groups": len(c)}), by_year])


def main() -> None:
    out = {}
    for tag, d in (("v4", DEST), ("v3_buggy", DEST / "v3_buggy")):
        T = pd.read_parquet(d / "trades.parquet", columns=["family", "t", "r_e0"]); F = pd.read_parquet(d / "features.parquet", columns=["net30"])
        out[tag] = ic(T, F)
    R = pd.DataFrame(out).round(4)
    print(R.to_string()); R.to_csv(REPORTS / "unified_net30_ic_v4.csv")


if __name__ == "__main__":
    main()
