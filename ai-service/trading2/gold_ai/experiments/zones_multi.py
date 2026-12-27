"""Zones v2 on many markets (owner choice 2026-12-11), exactly the gold setup, nothing re-tuned per market:
v2 zones and trades, monthly LightGBM on the last 6 months (pred > 0.1), H1 EMA50-slope trend filter,
base exits, max 3 open per market, 1R per trade. Each market's model learns only its own trades.

Run: python -m gold_ai.experiments.zones_multi [SYM ...]
  -> gold_ai/datasets/zones_v2_<SYM>/preds.parquet (GOLD reuses gold_ai/datasets/zones_v2), reports/zones_multi.txt
"""
from __future__ import annotations

import sys
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..settings import REPORTS
from .zones_build import CONFIGS, DATASETS, build
from .zones_model import PARAMS, ROUNDS, features, take
from .zones_trend import slope_at

MARKETS = ["GOLD", "SILVER", "EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF", "USDSEK", "USNDAQ100", "USSPX500",
           "BITCOIN"]
W, THR = 6, 0.1


def out_dir(sym: str):
    return DATASETS / ("zones_v2" if sym == "GOLD" else f"zones_v2_{sym}")


def run_market(sym: str) -> pd.DataFrame:
    t0 = time.time()
    tr, b = build(CONFIGS["v2"], sym)
    tr = tr.sort_values("j").reset_index(drop=True)
    X = features(tr, b)
    y = tr["r"].clip(-1.2, 5.0)
    tr["month"] = pd.to_datetime(tr["tday"]).dt.to_period("M")
    tr["exit_ns"] = b.index.as_unit("ns").asi8[tr["xi"].to_numpy()]
    p = pd.Series(np.nan, index=tr.index)
    months = sorted(tr["month"].unique())
    for M in months:
        if M < months[0] + W:
            continue
        start_ns = pd.Timestamp(M.start_time).tz_localize("America/New_York").tz_convert("UTC").value
        trm = (tr["month"] >= M - W) & (tr["month"] < M) & (tr["exit_ns"] < start_ns)
        tem = tr["month"] == M
        if trm.sum() < 500 or not tem.any():
            continue
        p[tem] = lgb.train(PARAMS, lgb.Dataset(X[trm], y[trm]), ROUNDS).predict(X[tem])
    tr["pred_w6"] = p
    h1 = b["close"].resample("1h").last().dropna()
    tr["slope_h1"] = slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"])
    tr["cost_r"] = (b["spread_px"].to_numpy()[tr["j"].to_numpy()]) / tr["risk"]
    tr["keep"] = take(tr, ((tr["pred_w6"] > THR) & (tr["side"] * tr["slope_h1"] > 0)).to_numpy())
    tr["market"] = sym
    d = out_dir(sym)
    d.mkdir(parents=True, exist_ok=True)
    tr.to_parquet(d / "multi_preds.parquet")
    print(f"{sym}: {len(tr)} trades, kept {tr.keep.sum()}, {time.time() - t0:.0f}s", flush=True)
    return tr


def main(syms: list[str]) -> None:
    for s in syms:
        run_market(s)


if __name__ == "__main__":
    main(sys.argv[1:] or MARKETS)
