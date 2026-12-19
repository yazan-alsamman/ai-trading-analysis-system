"""E2 samples, folds, feature arms and purge check (plan: gold_ai/plans/E2_PLAN.md sections 2-4)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..features.registry import FEATURES, NAMES, mirror
from ..settings import PKG, costs
from .common import decisions, labels

PLAN = PKG / "plans" / "E2_PLAN.md"
FEAT = PKG / "datasets" / "features_v1"
PREDS = PKG / "datasets" / "e2_preds"
H, M = 30, 1.5

# walk-forward folds: (name, first test day, last test day) on the NY trading-day calendar
FOLDS = [("F1", "2019-01-01", "2019-12-31"), ("F2", "2020-01-01", "2020-12-31"),
         ("F3", "2021-01-01", "2021-12-31"), ("F4", "2022-01-01", "2022-12-31"),
         ("F5", "2023-01-01", "2023-12-31"), ("F6", "2024-01-01", "2024-12-31"),
         ("F7", "2025-01-01", "2025-06-30")]
DEV_OOS, VAL_FOLDS = ["F1", "F2", "F3", "F4", "F5"], ["F6", "F7"]

_A1 = [*(f"ret_{n}" for n in (1, 5, 15, 30, 60, 120, 240)), "streak", "pos_60", "pos_240", "dhi_60", "dhi_240",
       "dlo_60", "dlo_240", "range_60", "rv_ratio", "cost_sigma", "spread_rel", "tickvol_rel", "eff_60",
       "ac1_60", "ac1_240", "skew_240", "kurt_240", "vr5_240"]
_A2_ADD = [*(f"{tf}_{k}" for tf in ("m5", "m15") for k in ("body", "uwick", "lwick", "range")),
           "vol_regime", "h1_atr_rel", "dayrange_rel",
           *(n for n in NAMES if n.startswith(("ema_", "slope_", "rsi_"))), "adx_m15", "di_m15", "mtf_agree",
           *(n for n in NAMES if FEATURES[n]["group"] == "day")]
_A3_ADD = [n for n in NAMES if FEATURES[n]["group"] == "cross"]
_A4_ADD = [n for n in NAMES if FEATURES[n]["group"] == "time"]
ARMS = {"A1": _A1, "A2": _A1 + _A2_ADD, "A3": _A1 + _A2_ADD + _A3_ADD, "A4": _A1 + _A2_ADD + _A3_ADD + _A4_ADD}
assert [len(v) for v in ARMS.values()] == [25, 55, 73, 80], [len(v) for v in ARMS.values()]
assert set(ARMS["A4"]) == set(NAMES)


def load_rows() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (meta, X_buy) where meta has one row per (decision, side) with the side's feature view
    in columns NAMES, and X_buy is the BUY view indexed by g (for the control model)."""
    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])]
    lab = labels(H, g, cols=["g", "side", "m", "r_gross", "r_net", "reason_gross"])
    lab = lab[lab["m"] == M].drop(columns="m")
    F = pd.read_parquet(FEAT / "features.parquet").set_index("g")
    F = F.loc[F.index.isin(lab["g"].unique())]
    comm = costs()["commission_lot_rt"] / costs()["contract_oz"]
    gi = g.set_index("g")
    parts = []
    for side, view in ((1, F), (-1, mirror(F))):
        parts.append(lab[lab["side"] == side].join(view, on="g"))
    df = pd.concat(parts, ignore_index=True)
    meta = gi.reindex(df["g"])
    df["t_dec"] = meta["t_dec"].to_numpy()
    df["ny_hour"] = (meta["ny_mod"].to_numpy() // 60).astype(np.int8)
    df["sigma15"] = meta["sigma15"].to_numpy()
    df["c_hat"] = ((df["cost_sigma"].astype(np.float64) * df["sigma15"] + comm)
                   / (df["d"].astype(np.float64) + comm)).astype(np.float32)        # plan 6.1, ex ante
    df["r_net_x2"] = (df["r_net"] - df["cost_r"]).astype(np.float32)              # one more cost unit
    df["tp_gross"] = (df["reason_gross"] == 2).astype(np.int8)
    df["month"] = pd.DatetimeIndex(df["t_dec"]).tz_localize(None).to_period("M").astype(str)
    df["tday"] = pd.to_datetime(df["tday"])
    df["fold"] = ""
    td = df["tday"]
    for name, a, b in FOLDS:
        df.loc[(td >= a) & (td <= b), "fold"] = name
    df = df.sort_values(["t_dec", "side"], ascending=[True, False]).reset_index(drop=True)
    return df, F


def split(df: pd.DataFrame, fold: str) -> tuple[np.ndarray, np.ndarray]:
    """Expanding train set ending one full trading day before the fold's first test day."""
    test = (df["fold"] == fold).to_numpy()
    first = df.loc[test, "tday"].min()
    days = pd.DatetimeIndex(np.sort(df["tday"].unique()))
    k = days.searchsorted(first)
    last_train_day = days[k - 2] if k >= 2 else None              # embargo: skip the day before the test
    train = (df["tday"] <= last_train_day).to_numpy()
    exit_max = pd.Timestamp(df.loc[train, "t_dec"].max()) + pd.Timedelta(minutes=H + 1)
    if exit_max >= pd.Timestamp(df.loc[test, "t_dec"].min()):
        raise RuntimeError(f"purge failed for {fold}")
    return train, test
