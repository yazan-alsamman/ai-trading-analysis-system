"""Export INTRA-5's walk-forward signals (research TRAIL12 scores, monthly threshold, one side per minute, no position cap)
for the MT5 Strategy Tester. Times are written in TRADE-SERVER wall-clock epochs (FxPro = Europe/Athens), because in the
tester TimeCurrent() is server time. Output: <MT5 Common>/Files/intra5_signals_hist.csv
   id,sig_srv,side,sl_dist,exit_srv,score
usage: python scripts/intra5_export_mt5.py [--start 2025-01-01] [--end 2026-11-27] [--scores intra5_scores_regens.npy --out intra5_signals_hist_cd.csv]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config, intra5

ap = argparse.ArgumentParser()
ap.add_argument("--start", default="2025-01-01")
ap.add_argument("--end", default="2026-11-27")
ap.add_argument("--scores", default="intra5_scores_trail12.npy", help="data/processed/<file>: walk-forward scores to use")
ap.add_argument("--out", default="intra5_signals_hist.csv")
a = ap.parse_args()
R = pd.read_parquet(config.DATA / "processed" / "intra5_rows.parquet")
p = np.load(config.DATA / "processed" / a.scores)
R["score"] = p
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M")
tdays = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
S = R[sel].sort_values(["i", "score"], ascending=[True, False]).drop_duplicates("i")
S = S[(S.entry_time >= pd.Timestamp(a.start, tz="UTC")) & (S.entry_time < pd.Timestamp(a.end, tz="UTC"))]
# signal = close of the signal bar; exit = the research forced exit (16:55 NY / 5 min before USD high news)
sig_utc = S.entry_time                                   # entry bar open = signal bar close
cal = cal_mod.load_all()
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
day = (sig_utc.dt.tz_convert("America/New_York") - pd.Timedelta(hours=18)).dt.tz_localize(None).dt.normalize() + pd.Timedelta(days=1)
fe = day_end_utc(pd.DatetimeIndex(day))
nxt = next_news_utc(cal, pd.DatetimeIndex(sig_utc)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)


def srv(ts):
    loc = pd.DatetimeIndex(ts).tz_convert(config.SERVER_TZ).tz_localize(None)
    return (loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)


out = pd.DataFrame({"id": srv(sig_utc) * 10 + (S.side.to_numpy() + 1), "sig_srv": srv(sig_utc), "side": S.side.to_numpy(),
                    "sl_dist": S.risk.to_numpy().round(3), "exit_srv": srv(fe), "score": S.score.round(4).to_numpy()})
out = out[out.exit_srv > out.sig_srv]
from tsr.mt5feed import connect  # noqa: E402
m = connect(); common = Path(m.terminal_info().commondata_path) / "Files"; m.shutdown()
dst = common / a.out
out.to_csv(dst, index=False)
print(dst, len(out), "signals", out.sig_srv.min(), out.sig_srv.max(), " per day ~", round(len(out) / S.d.nunique(), 1))
print("research avg R of these signals (no cap, Raw costs):", round(S.r.mean(), 4))
