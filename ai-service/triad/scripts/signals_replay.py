"""Replay a Telegram channel's gold calls on FxPro M1 bars and compare with what the channel claims. 2026-11-25.

Calls come from scripts/signals_parse.py. Kept: valid side/entry/SL (risk $0.5–40, entry ≥ 100); TP1 used only where
0 < TP1 reward/risk ≤ 20. Times are the message times (UTC); bars end 2026-11-05, later calls are skipped.
HOW A FOLLOWER WOULD TRADE (each call on its own, Raw costs = FxPro Raw spread + commission):
  NOW / no type: market at the next minute's open; SL/TP at the posted prices.
  LIMIT / STOP: pending at the posted price for 24 h; the posted SL/TP.
  T1   : full exit at TP1 or SL (48 h time stop).
  T1BE : half at TP1, SL to entry, rest to the last numeric TP (48 h time stop).
CHECKS: posted NOW price vs the FxPro price at that minute (late or broker gap); ✅/❌ marks the channel edited in vs the replay;
  deleted message ids right after calls vs the channel's normal deletion rate; how long after posting messages were edited.
usage: python scripts/signals_replay.py <slug>
"""
import sys

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

slug = sys.argv[1]
RAW = INSTRUMENTS["XAUUSD"]["cost"]
df = pd.read_parquet(config.DATA / "signals" / f"{slug}_parsed.parquet")
bars = load_bars("XAUUSD", allow_lockbox=True)
idx = bars.index
n0 = len(df)
df["risk"] = (df.entry - df.sl) * df.side
df["rr1"] = (df.tp1 - df.entry) * df.side / df.risk
df["rr_last"] = (df.tp_last - df.entry) * df.side / df.risk
df = df[(df.entry >= 100) & (df.risk >= 0.5) & (df.risk <= 40) & (df.ts < idx[-1] - pd.Timedelta(days=3))].reset_index(drop=True)
df = df[df.ts >= idx[0]].reset_index(drop=True)
tp_ok = (df.rr1 > 0) & (df.rr1 <= 20)
print(f"calls parsed {n0}, usable {len(df)}, with valid TP1 {tp_ok.sum()}")

# minute of the message and the FxPro price then
mi = idx.searchsorted(df.ts.dt.floor("min"), side="right") - 1
gap_min = (df.ts - idx[mi]).dt.total_seconds() / 60
mkt = bars.close.to_numpy()[mi]
df["fx_close"] = mkt
df["market_open_gap_min"] = gap_min
is_now = df.otype.isin(["now", "now?"])
diff = (df.entry - mkt) * df.side                    # + = posted price better than the market (posted late / after the move)
dnow = diff[is_now & (gap_min < 5)]
print("\nNOW calls: posted price − FxPro price at that minute, in $ (side-adjusted; + = price already moved against a follower)")
print(dnow.describe().round(2).to_string())
print("share |diff| > $1:", round((dnow.abs() > 1).mean(), 3), "| in risk units median:",
      round((dnow / df.risk[dnow.index]).median(), 3))

etype = np.where(is_now, "market", np.where(df.otype == "stop", "stop", "limit"))
# a 'limit' posted on the wrong side of price is really a stop entry (and vice versa)
wrong = (etype == "limit") & ((df.entry - mkt) * df.side > 0)
etype = np.where(wrong, "stop", etype)
base = pd.DataFrame({"ts": df.ts.dt.floor("min"), "side": df.side, "entry_type": etype,
                     "entry_price": np.where(is_now, np.nan, df.entry), "expiry_bars": np.where(is_now, 1, 1440),
                     "sl": df.sl, "time_stop_bars": 2880})
v1 = base.copy(); v1["tp"] = np.where(tp_ok, df.tp1, np.nan)
s1 = simulate(bars, v1, RAW)
v2 = base.copy()
v2["tp"] = np.where(tp_ok & (df.rr_last > df.rr1), df.tp_last, np.nan)
v2["partial_r"] = np.where(tp_ok, df.rr1, np.nan); v2["partial_frac"] = 0.5; v2["be_trigger_r"] = np.where(tp_ok, df.rr1, np.nan)
s2 = simulate(bars, v2, RAW)
df["filled"] = s1.filled.to_numpy()
df["r_T1"] = np.where(s1.filled, s1.r, np.nan)
df["r_T1BE"] = np.where(s2.filled, s2.r, np.nan)
df["reason_T1"] = s1.reason.to_numpy()
df["pts_T1"] = df.r_T1 * df.risk * 10                 # channel "points" = $0.10

rows = []
for y, g in list(df.groupby(df.ts.dt.year)) + [("ALL", df)]:
    f = g[g.filled & tp_ok[g.index]]
    rows.append({"year": y, "calls": len(g), "filled": int(g.filled.sum()), "median_risk_$": g.risk.median(),
                 "median_TP1_RR": g.rr1[tp_ok[g.index]].median(),
                 "T1 win%": (f.reason_T1 == "tp").mean(), "T1 avg R": f.r_T1.mean(), "T1 total R": f.r_T1.sum(),
                 "T1BE avg R": g.r_T1BE.mean(), "T1BE total R": g.r_T1BE.sum(),
                 "T1 t": f.r_T1.mean() / (f.r_T1.std() / np.sqrt(len(f))) if len(f) > 2 else np.nan})
Y = pd.DataFrame(rows)
print("\nREPLAY (net R per call, Raw costs)\n" + Y.round(3).to_string(index=False))

# channel marks vs replay
mk = df[tp_ok & df.filled].copy()
mk["claims_win"] = mk.text.str.contains("✅") & ~mk.text.str.contains("❌")
mk["claims_loss"] = mk.text.str.contains("❌|🔴SL|SL ❌")
mk["replay"] = np.where(mk.reason_T1 == "tp", "TP1", np.where(mk.reason_T1 == "sl", "SL", "other"))
print("\nchannel ✅/❌ marks vs replay outcome (T1)")
print(pd.crosstab(np.select([mk.claims_loss, mk.claims_win], ["marked ❌", "marked ✅ only"], "no mark"), mk.replay).to_string())

# edits and deletions
ed = ((df.edited_ts - df.ts).dt.total_seconds() / 60).dropna()
print("\nminutes from posting to last edit (calls):", ed.quantile([.25, .5, .75, .9, .99]).round(1).to_dict())
pd.DataFrame(Y).to_csv(config.REPORTS / f"signals_{slug}_by_year.csv", index=False)
df.drop(columns="text").to_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
