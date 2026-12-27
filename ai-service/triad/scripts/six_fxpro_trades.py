"""The user's six demo strategies (old project, gold_live.five_trades with ROUND) on the FxPro GOLD export, with entry/exit
times. Run with the OLD project's interpreter from its folder. Writes D:\trading_senior\data\processed\six_fxpro_trades.parquet."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path.cwd()))
from app.research import gold_exam as ge  # noqa: E402
from app.research import gold_live as glive  # noqa: E402

DATA = Path(__import__("os").environ.get("TSR_DATA", Path(__file__).resolve().parents[1] / "data"))
fr = ge.frames_from_lines(glive.fx_lines(DATA / "raw" / "GOLD_M1_201501020000_202611052359.csv"))
_, every, _, cx = glive.five_trades(fr, with_round=True)
ts = pd.to_datetime(cx.m["ts_utc"].to_numpy(), utc=True); cl = pd.to_datetime(cx.m["close_utc"].to_numpy(), utc=True)
every["entry_time"] = ts[every.i.to_numpy()]; every["exit_time"] = cl[every.j.to_numpy().astype(int)]
every[["strategy", "dir", "risk", "entry", "net", "net_slip", "exit", "entry_time", "exit_time"]].to_parquet(
    DATA / "processed" / "six_fxpro_trades.parquet")
print(len(every), every.entry_time.min(), every.entry_time.max()); print(every.groupby("strategy").net_slip.agg(["size", "mean"]).round(3))
