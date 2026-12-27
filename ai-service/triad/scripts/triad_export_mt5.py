"""TRIAD (docs/TRIAD.md) 2026 signals as MT5 Strategy Tester files, one per brain, in <MT5 Common>/Files (server-time epochs):
  triad_levels_2026.csv  — LEVELS (v1.2): scripts/v12_export_mt5.py from 2026-01-01 (2x-weight trades written twice)
  triad_trend_2026.csv   — TREND (INTRA-5 C+D): scripts/intra5_export_mt5.py with the C+D scores, 2026-01-01 → 2026-11-06
  triad_swarm_2026.csv   — SWARM (INTRA-F-6 FIX + arm F): the arm F 2026 book (data/processed/intra_fx_step3_books.parquet)
Columns: id,sig_srv,side,sl_dist,exit_srv,score. usage: python scripts/triad_export_mt5.py"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal" / "Common" / "Files"
py = sys.executable
# LEVELS
subprocess.run([py, "scripts/v12_export_mt5.py", "--start", "2026-01-01"], check=True)
shutil.copyfile(COMMON / "v12_signals_hist.csv", COMMON / "triad_levels_2026.csv")
# TREND
subprocess.run([py, "scripts/intra5_export_mt5.py", "--scores", "intra5_scores_regens.npy", "--start", "2026-01-01",
                "--end", "2026-11-06", "--out", "triad_trend_2026.csv"], check=True)
# SWARM
B = pd.read_parquet(config.DATA / "processed" / "intra_fx_step3_books.parquet")
B = B[B.book.str.startswith("ARM F")].sort_values("entry_idx")
D = load(); idx = D["bars"].index; cal = cal_mod.load_all()


def srv(ts):
    loc = pd.DatetimeIndex(ts).tz_convert(config.SERVER_TZ).tz_localize(None)
    return np.asarray((loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1))


i = B.i.to_numpy()
fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
out = pd.DataFrame({"sig_srv": srv(B.entry_time), "side": B.side.to_numpy(), "sl_dist": 15.0, "exit_srv": srv(fe),
                    "score": B.score.round(4).to_numpy()})
out = out[out.exit_srv > out.sig_srv]
out.insert(0, "id", out.sig_srv * 100 + out.groupby("sig_srv").cumcount())
assert out.id.is_unique
out.to_csv(COMMON / "triad_swarm_2026.csv", index=False)
for f in ("triad_levels_2026.csv", "triad_trend_2026.csv", "triad_swarm_2026.csv"):
    t = pd.read_csv(COMMON / f)
    print(f, len(t), "signals", pd.to_datetime(t.sig_srv.min(), unit="s"), "->", pd.to_datetime(t.sig_srv.max(), unit="s"), "(server time)")
print("SWARM research: trades", len(B), "R", round(B.r.mean(), 3), "total", round(B.r.sum(), 1))
