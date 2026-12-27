"""What is the channel's METHOD, and would it work with other management? (2026-11-25)

1. PROFILE of the calls at the message minute: NY hour, with/against H1 trend and H4 slope, day move, the last-60-min move
   (chasing vs buying dips), place in the day range, distance to day high/low and to previous day high/low, round entries.
2. DIRECTION TEST, free of their SL/TP: side × (price after h minutes − price at the call) / H1 ATR for h = 15, 60, 240 and to
   16:55 NY, compared with the same numbers for random minutes (placebo) at the same hours.
3. OTHER MANAGEMENT (market entry at the next open, Raw costs), chosen on calls 2022–2024, checked on 2025–2026:
   THEIRS   their SL, TP1                       W1   SL 1 ATR, TP 1R          W2   SL 1.5 ATR, no TP, out 16:55 NY (v1.2-like)
   W3       SL 1.5 ATR, TP 2R, out 16:55        W4   their SL, TP 3R          W5   their SL × 2, TP at the same 2× distance
   REV-*    the same with the side reversed (fade the channel)
   "promising" = avg ≥ +0.05R in BOTH halves (12 variants per channel → expect ~1 lucky pass at random).
usage: python scripts/signals_method.py <slug>
"""
import sys

import numpy as np
import pandas as pd

from tsr import config, m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.levels import day_end_utc

slug = sys.argv[1]
RAW = INSTRUMENTS["XAUUSD"]["cost"]
df = pd.read_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
df = df[(df.rr1 > 0) & (df.rr1 <= 20)].reset_index(drop=True)
D = m2r.load(allow_lockbox=True)
bars, arr, idx, lv = D.bars, D.arr, D.idx, D.lv
c, A = arr["close"], arr["atr_h1"]
i = idx.searchsorted(df.ts.dt.floor("min"), side="right") - 1
ok = np.isfinite(A[i]) & np.isfinite(arr["atr_d1"][i])
df, i = df[ok].reset_index(drop=True), i[ok]
s, a, d1 = df.side.to_numpy().astype(float), A[i], arr["atr_d1"][i]
ny_hour = idx[i].tz_convert("America/New_York").hour
dh, dl = arr["day_high"][i], arr["day_low"][i]
P = pd.DataFrame({
    "NY hour": ny_hour, "side": df.side,
    "with H1 trend (side×(close−EMA50)/ATR)": s * (c[i] - arr["ema50_h1"][i]) / a,
    "with H4 slope": s * (arr["ema20_h4"][i] - arr["ema20_h4_prev"][i]) / a,
    "day move in call direction (/D1 ATR)": s * (c[i] - arr["day_open"][i]) / d1,
    "last 60 min move in call direction (/ATR)": s * (c[i] - arr["close_lag60"][i]) / a,
    "last 15 min move in call direction (/ATR)": s * (c[i] - arr["close_lag15"][i]) / a,
    "place in day range (0 = low end for buys)": np.where(s > 0, (c[i] - dl), (dh - c[i])) / np.maximum(dh - dl, 1e-9),
    "room to day extreme ahead (/ATR)": np.where(s > 0, dh - c[i], c[i] - dl) / a,
    "room to prev-day level ahead (/ATR)": np.where(s > 0, arr["pdh"][i] - c[i], c[i] - arr["pdl"][i]) / a,
    "their SL in ATR": df.risk / a, "their TP1 in R": df.rr1,
    "entry is a round $5": (np.round(df.entry) % 5 == 0).astype(int)})
print(f"=== {slug}: {len(df)} calls | buys {np.mean(s > 0):.0%}")
print("\n1. PROFILE (median, and share > 0 for the signed ones)")
prof = pd.DataFrame({"median": P.median(), "share>0": (P > 0).mean()})
print(prof.round(2).to_string())
print("calls by NY hour:", pd.Series(ny_hour).value_counts(normalize=True).sort_index().round(2).to_dict())

# 2. direction test vs placebo minutes at the same NY hours
end = idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()[i])), side="left") - 1
rng = np.random.default_rng(0)
cand = np.flatnonzero(np.isfinite(A) & (D.year >= 2022))
pool = pd.Series(cand).groupby(pd.Series(idx[cand].tz_convert("America/New_York").hour)).apply(np.array)


def fwd(ii, sd, h):
    j = np.minimum(ii + h, len(c) - 1) if np.isscalar(h) else h
    return sd * (c[j] - c[ii]) / A[ii]


rows = []
pl_i = np.array([rng.choice(pool[hh]) for hh in ny_hour])
pl_s = rng.choice([-1.0, 1.0], len(pl_i))
pl_end = idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()[pl_i])), side="left") - 1
for name, h, hp in (("15 min", 15, 15), ("60 min", 60, 60), ("240 min", 240, 240), ("to 16:55 NY", end, pl_end)):
    x, z = fwd(i, s, h), fwd(pl_i, pl_s, hp)
    rows.append({"horizon": name, "calls: mean ATR in their direction": np.nanmean(x), "calls: share moving their way": np.nanmean(x > 0),
                 "t": np.nanmean(x) / (np.nanstd(x) / np.sqrt(np.isfinite(x).sum())),
                 "placebo random side: mean": np.nanmean(z), "placebo: share": np.nanmean(z > 0)})
print("\n2. DOES PRICE GO THEIR WAY? (no SL/TP; ATR units)\n" + pd.DataFrame(rows).round(3).to_string(index=False))
# by profile buckets at 240 min
x240 = fwd(i, s, 240)
for col in ("with H1 trend (side×(close−EMA50)/ATR)", "last 60 min move in call direction (/ATR)", "place in day range (0 = low end for buys)"):
    b = pd.qcut(P[col].rank(method="first"), 4, labels=["Q1 low", "Q2", "Q3", "Q4 high"])
    print(f"   240-min move their way by «{col}»:", pd.Series(x240).groupby(b.to_numpy()).mean().round(3).to_dict())

# 3. other management
fe = day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()[i]))
half = np.where(df.ts.dt.year <= 2024, "2022-24 (choose)", "2025-26 (check)")


def sim(side, sl_dist, tp_r=np.nan, force=None):
    o = pd.DataFrame({"ts": idx[i], "side": side, "entry_type": "market", "sl_dist": sl_dist, "tp_r": tp_r, "time_stop_bars": 2880})
    if force is not None:
        o["force_exit_ts"] = force
    r = simulate(bars, o, RAW)
    return np.where(r.filled, r.r, np.nan)


V = {}
for pre, sd in (("", df.side.to_numpy()), ("REV-", -df.side.to_numpy())):
    V[pre + "THEIRS SL, TP1"] = sim(sd, df.risk.to_numpy(), df.rr1.to_numpy())
    V[pre + "W1 SL 1ATR TP 1R"] = sim(sd, a, 1.0)
    V[pre + "W2 SL 1.5ATR no TP 16:55"] = sim(sd, 1.5 * a, np.nan, fe)
    V[pre + "W3 SL 1.5ATR TP 2R 16:55"] = sim(sd, 1.5 * a, 2.0, fe)
    V[pre + "W4 their SL TP 3R"] = sim(sd, df.risk.to_numpy(), 3.0)
    V[pre + "W5 their SL×2 TP same 2×"] = sim(sd, 2 * df.risk.to_numpy(), df.rr1.to_numpy())
rows = []
for k, r in V.items():
    row = {"variant": k}
    for hn in ("2022-24 (choose)", "2025-26 (check)"):
        m = (half == hn) & np.isfinite(r)
        row[f"{hn} n"] = int(m.sum()); row[f"{hn} avg R"] = r[m].mean(); row[f"{hn} win"] = np.mean(r[m] > 0)
    row["promising"] = "YES" if row["2022-24 (choose) avg R"] >= 0.05 and row["2025-26 (check) avg R"] >= 0.05 else ""
    rows.append(row)
T = pd.DataFrame(rows)
print("\n3. OTHER MANAGEMENT (net R, Raw costs)\n" + T.round(3).to_string(index=False))
T.to_csv(config.REPORTS / f"signals_{slug}_method.csv", index=False)
