"""Extra checks on a replayed channel (2026-11-25): broker offset vs lateness, generous replay, zero-cost, deletions by outcome.
usage: python scripts/signals_checks.py <slug> <result.json>"""
import json, sys
import numpy as np, pandas as pd
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars

slug, src = sys.argv[1], sys.argv[2]
RAW = INSTRUMENTS["XAUUSD"]["cost"]
ZERO = CostModel(commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0, slip_market=0.0, slip_stop=0.0)
df = pd.read_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
bars = load_bars("XAUUSD", allow_lockbox=True)
now = df.otype.isin(["now", "now?"]) & (df.market_open_gap_min < 5)
d = (df.entry - df.fx_close)
print("NOW calls: posted − FxPro bid close ($), by side (broker offset shows as + for both sides; lateness as opposite signs)")
print(d[now].groupby(df.side[now]).median().round(2).to_dict(), "| side-adjusted median", round((d * df.side)[now].median(), 2))
off = d[now].median() if False else (d[now & (df.side == 1)].median() + d[now & (df.side == -1)].median()) / 2
late = ((d * df.side)[now] - 0).median()
print(f"estimated broker offset ${off:.2f}; side-adjusted move after posting (+off removed): "
      f"{((d - off) * df.side)[now].median():.2f} $ = {(((d - off) * df.side) / df.risk)[now].median():.3f} R")

ok = (df.rr1 > 0) & (df.rr1 <= 20)
g = df[ok & df.otype.isin(["now", "now?"])].copy()
# generous: fill exactly at the posted price, posted distances (no lateness, no offset) → limit at posted price shifted to FxPro
shift = g.fx_close - g.entry
for name, cost in (("Raw", RAW), ("zero cost", ZERO)):
    for mode in ("follower (market, posted levels)", "generous (posted entry & distances, filled at once)"):
        if mode.startswith("follower"):
            o = pd.DataFrame({"ts": g.ts.dt.floor("min"), "side": g.side, "entry_type": "market", "sl": g.sl, "tp": g.tp1,
                              "time_stop_bars": 2880})
        else:
            o = pd.DataFrame({"ts": g.ts.dt.floor("min"), "side": g.side, "entry_type": "market",
                              "sl_dist": g.risk, "tp_r": g.rr1, "time_stop_bars": 2880})
        s = simulate(bars, o, cost)
        r = s.r[s.filled]
        print(f"{name:9s} | {mode:52s} n={len(r)} win {np.mean(s.reason[s.filled] == 'tp'):.3f} avg {r.mean():+.3f}R total {r.sum():+.1f}R")

# deletions by outcome
ms = json.load(open(src, encoding="utf-8"))["messages"]
ids = np.array([m["id"] for m in ms]); tt = pd.to_datetime([int(m["date_unixtime"]) for m in ms], unit="s", utc=True)
missing = np.setdiff1d(np.arange(ids[0], ids[-1] + 1), ids)
pos = np.searchsorted(ids, missing) - 1
del_t = tt[np.clip(pos, 0, len(tt) - 1)]
del_t = np.sort(del_t.to_numpy())
f = df[df.filled & ok].copy()
a = f.ts.dt.tz_localize(None).to_numpy("datetime64[ns]") if f.ts.dt.tz is not None else f.ts.to_numpy()
del_n = del_t.astype("datetime64[ns]")
for h in (2, 24):
    f[f"del_{h}h"] = np.searchsorted(del_n, a + np.timedelta64(h, "h")) - np.searchsorted(del_n, a)
print("\nmean deleted messages in the hours after a call, by replayed outcome (T1):")
print(f.groupby("reason_T1")[["del_2h", "del_24h"]].mean().round(3).to_string())
print("deleted ids per day overall:", round(len(missing) / ((tt[-1] - tt[0]).days), 2))
