"""Dump the raw LEVELS candidates (all level breaks, before the model) to gold_ai/datasets/raw_cands/levels.parquet.
    D:/trading_senior/.venv/Scripts/python.exe research/common/dump_levels_cands.py
"""
from __future__ import annotations

import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from canon import canonical  # noqa: E402
from run_t4 import COST  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import build_trades  # noqa: E402

END = pd.Timestamp("2026-11-05 22:00", tz="UTC")

if __name__ == "__main__":
    full = load_bars("XAUUSD", allow_lockbox=True)
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    b = full[full.index < END]; c = cal[cal.ts < END + pd.Timedelta(days=2)]
    t, X = canonical(*build_trades(b, c, COST, 25.0))
    print(t.shape, list(t.columns))
    out = os.path.join(HERE, "..", "..", "gold_ai", "datasets", "raw_cands")
    os.makedirs(out, exist_ok=True)
    t.to_parquet(os.path.join(out, "levels.parquet"))
