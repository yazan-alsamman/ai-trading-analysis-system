"""Export v1.2's historical trades as an MT5 Strategy Tester signal file for INTRA5_Bridge (tester mode).

Sources, the same trades as reports/combo_v12_intra5.md:
- 2025: walk-forward v1.2 (`tsr.pipeline`);
- 2026-01-12 → 2026-11-05: reports/lockbox_v12_trades.csv.

The ≤ 3-open book and the top-2% 2× weight are already applied. The EA's tester reader ignores the weight column, so each 2×
trade is written TWICE (two 1× positions = 2× risk). Several trades can share a minute (stacked level breaks), so
id = server epoch × 100 + a running number within that minute.

Format, in server-time epochs (Europe/Athens):
    id,sig_srv,side,sl_dist,exit_srv,score
exit = the research forced exit (16:55 NY, or 5 min before the next USD high-impact release).

Output: %APPDATA%/MetaQuotes/Terminal/Common/Files/v12_signals_hist.csv
usage: python scripts/v12_export_mt5.py [--start 2025-01-01]
"""
import argparse
import os
from pathlib import Path

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import day_end_utc
from tsr.pipeline import apply_v12, build_trades, walk_forward

ap = argparse.ArgumentParser()
ap.add_argument("--start", default="2025-01-01")
a = ap.parse_args()
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
p, _ = walk_forward(t, X)
d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
d = d[d.entry_time < "2026-01-01"][["entry_time", "side", "risk", "w", "r"]]
lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_time", "side", "risk", "w", "r"]]
V = pd.concat([d, lb]); V["entry_time"] = pd.to_datetime(V.entry_time, utc=True)
V = V[(V.entry_time >= pd.Timestamp(a.start, tz="UTC")) & (V.w > 0)].sort_values("entry_time").reset_index(drop=True)
cal = cal_mod.load_all()
sig = pd.DatetimeIndex(V.entry_time)
day = (sig.tz_convert("America/New_York") - pd.Timedelta(hours=18)).tz_localize(None).normalize() + pd.Timedelta(days=1)
fe = day_end_utc(pd.DatetimeIndex(day))
nxt = next_news_utc(cal, sig) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)


def srv(ts):
    loc = pd.DatetimeIndex(ts).tz_convert(config.SERVER_TZ).tz_localize(None)
    return np.asarray((loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1))


base = pd.DataFrame({"sig_srv": srv(sig), "side": V.side.to_numpy(),
                     "sl_dist": V.risk.to_numpy().round(3), "exit_srv": srv(fe), "score": V.w.to_numpy()})
out = pd.concat([base, base[V.w.to_numpy() >= 2]]).sort_values("sig_srv", kind="stable").reset_index(drop=True)
out = out[out.exit_srv > out.sig_srv]
out.insert(0, "id", out.sig_srv * 100 + out.groupby("sig_srv").cumcount())
assert out.id.is_unique
dst = Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal" / "Common" / "Files" / "v12_signals_hist.csv"
out.to_csv(dst, index=False)
print(dst, "rows", len(out), "(trades", len(V), ", 2x trades", int((V.w >= 2).sum()), ")",
      pd.Timestamp(V.entry_time.min()).date(), "→", pd.Timestamp(V.entry_time.max()).date())
print("research: sum of weighted R", round((V.w * V.r).sum(), 1), " avg R per trade", round(V.r.mean(), 3))
