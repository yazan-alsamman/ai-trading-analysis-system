"""Replay test of the live service against the research backtest (gold, dev data).

1. The live engine runs on a rolling 120-day buffer that grows day by day over START → END (no look-ahead possible:
   each evaluation only has bars up to that day).
2. Reference: the research pipeline on the full history (build_trades) scored with the SAME live model.
3. Checks: (a) V12 signals identical (bar, side, level), (b) REV2 / COMPRESS identical, (c) model scores close
   (rolling-buffer warm-up differences only), (d) the tracker's R equals the simulator's R for the same trades.
"""
import sys

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import CostModel, INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, compress
from tsr.live.engine import SignalEngine
from tsr.live.feed import ReplayFeed
from tsr.live.tracker import Tracker
from tsr.pipeline import build_trades

START, END = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("2025-09-01", "2025-12-31")
cal = cal_mod.load()
eng = SignalEngine(cal)
feed = ReplayFeed(START, END)
tr = Tracker(config.DATA / "live_replay_check", fresh=True)
for f in (config.DATA / "live_replay_check").glob("trades_*.csv"):
    f.unlink()
sigs = []
while not feed.done():
    new = feed.poll()
    if new.empty:
        continue
    s, _ = eng.evaluate(feed.bars, new.index[0] - pd.Timedelta(minutes=1))
    sigs += s
    by_bar = {}
    for x in s:
        by_bar.setdefault(x.bar_ts, []).append(x)
    for ts, row in new.iterrows():
        tr.on_bar(ts, row.open, row.high, row.low, row.close, row.spread)
        for x in by_bar.get(ts, []):
            tr.accept(x)
live = pd.DataFrame([{"book": x.book, "bar_ts": x.bar_ts, "side": x.side, "level": x.info.get("level"),
                      "score": x.info.get("score"), "w": x.weight} for x in sigs])

# reference
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal, gi["cost"], gi["round_step"], k=1.5)
v = eng.art["v12"]
t["score"] = v["model"].predict_proba(X[v["features"]])[:, 1]
t["bar_ts"] = bars.index[t.sig_i.to_numpy()]
win = (t.bar_ts >= pd.Timestamp(START, tz="UTC")) & (t.bar_ts < pd.Timestamp(END, tz="UTC"))
ref = t[win]
ref_v12 = ref[ref.score >= v["thr5"]]
ref_rev = ref[ref.score <= v["thr_bottom2"]]
ctx = Ctx(bars, cal)
ce = compress(ctx)
ce = ce.assign(day=ctx.day[ce.i.to_numpy()]).sort_values("i").drop_duplicates("day")
ce["bar_ts"] = bars.index[ce.i.to_numpy()]
ref_cmp = ce[(ce.bar_ts >= pd.Timestamp(START, tz="UTC")) & (ce.bar_ts < pd.Timestamp(END, tz="UTC"))]


def keyset(df, side_col="side", sign=1):
    return set(zip(df.bar_ts, df[side_col] * sign, np.round(df.level.astype(float), 2)))


def cmp(name, lv, rf):
    a, b = keyset(lv), rf
    return {"book": name, "live": len(a), "reference": len(b), "both": len(a & b),
            "only_live": sorted(a - b)[:5], "only_reference": sorted(b - a)[:5]}


rows = [cmp("V12", live[live.book == "V12"], keyset(ref_v12)),
        cmp("REV2", live[live.book == "REV2"], keyset(ref_rev, sign=-1)),
        cmp("COMPRESS", live[live.book == "COMPRESS"],
            set(zip(ref_cmp.bar_ts, ref_cmp.side, np.round(ref_cmp.ref.astype(float), 2))))]
R = pd.DataFrame(rows)
# score agreement on common V12 candidates
m = live[live.book.isin(["V12", "REV2"])].merge(ref.assign(level=ref.level.round(2)), on=["bar_ts", "level"],
                                                   suffixes=("_live", "_ref"))
score_diff = (m.score_live - m.score_ref).abs()
# tracker vs simulator on the same V12 trades (no costs in the tracker → compare with zero-cost simulation)
h = tr.history("V12")
zero = CostModel(commission_per_lot_side=0, spread_mult=1.0, spread_add=0.0, min_spread=0.0, slip_market=0.0,
                 slip_stop=0.0)
cmp_r = None
if len(h):
    o = pd.DataFrame({"ts": pd.to_datetime(h.signal_ts) - pd.Timedelta(minutes=1), "side": h.side,
                      "entry_type": "market", "sl_dist": h.sl_dist, "force_exit_ts": pd.to_datetime(h.force_exit)})
    s = simulate(bars, o, zero)
    cmp_r = pd.DataFrame({"tracker_r": h.r.to_numpy(), "sim_r": s.r.to_numpy()})
md = [f"# Replay check {START} → {END}\n", __doc__.replace("\n", "  \n"), R.to_markdown(index=False),
      f"\nScore difference on matched candidates (n={len(m)}): median {score_diff.median():.4f}, max {score_diff.max():.4f}.\n",
      (f"Tracker vs simulator on {len(cmp_r)} closed V12 trades: max |ΔR| = "
       f"{(cmp_r.tracker_r - cmp_r.sim_r).abs().max():.4f}; tracker sum {cmp_r.tracker_r.sum():.2f}R, "
       f"simulator sum {cmp_r.sim_r.sum():.2f}R (both before commission, same open-position limits not applied in the simulator).")
      if cmp_r is not None else "No closed V12 trades."]
(config.REPORTS / "replay_check.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
