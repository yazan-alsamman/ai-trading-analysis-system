"""Export the INTRA-F 2026 test picks (data/processed/intra_f_e_books.parquet) as MT5 Strategy Tester files for
mql5_intraf/INTRAF_Bridge.mq5. Server-time epochs (Europe/Athens). One file per book:
  Common\\Files\\intraf_signals_hist_separate.csv, intraf_signals_hist_top7.csv, intraf_signals_hist_consensus.csv
Columns: id,sig_srv,side,sl_dist,exit_srv,score (sl_dist = $15; exit = 16:55 NY or 5 min before USD high-impact news).
usage: python scripts/intra_f_export_mt5.py [--books intra_f_e2_books.parquet --suffix _6]   (six-family INTRA-F-6)"""
import argparse
import os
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

ap = argparse.ArgumentParser(); ap.add_argument("--books", default="intra_f_e_books.parquet"); ap.add_argument("--suffix", default="")
args = ap.parse_args()
B = pd.read_parquet(config.DATA / "processed" / args.books)
D = load(); idx = D["bars"].index
cal = cal_mod.load_all()
dst_dir = Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal" / "Common" / "Files"


def srv(ts):
    loc = pd.DatetimeIndex(ts).tz_convert(config.SERVER_TZ).tz_localize(None)
    return np.asarray((loc - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1))


for book, tag in (("SEPARATE", "separate"), ("TOP-7", "top7"), ("CONSENSUS", "consensus")):
    g = B[B.book == book].sort_values("entry_idx")
    i = g.i.to_numpy()
    sig = pd.DatetimeIndex(g.entry_time)                          # entry bar open = signal bar close
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"sig_srv": srv(sig), "side": g.side.to_numpy(), "sl_dist": 15.0, "exit_srv": srv(fe), "score": 1.0})
    out = out[out.exit_srv > out.sig_srv]
    out.insert(0, "id", out.sig_srv * 100 + out.groupby("sig_srv").cumcount())
    assert out.id.is_unique
    dst = dst_dir / f"intraf_signals_hist_{tag}{args.suffix}.csv"
    out.to_csv(dst, index=False)
    print(dst, len(out), "signals | research R", round(g.r.mean(), 3), "total", round(g.r.sum(), 1))
