"""Key Level Rejection (strategy pasted by the user, 2026-11-24) — gold, dev data, 2019–2025.
Rules translated BEFORE running (no tuning):

LEVELS, fixed each morning (start of the trading day, 18:00 NY): previous day high/low, previous week high/low,
  round numbers every $25 (a $50 level counts twice), and ZONES = H1 swing points (2 bars each side) of the previous
  5 days that have at least one other swing within 0.25 × H1 ATR ("price turned there 2–3 times").
  Levels closer than 0.25 × H1 ATR are merged; STRENGTH = number of ingredients (PD, PW, round $25, round $50, zone).
SETUP (sell at resistance; buy is the mirror) on M15:
  1. the 3 M15 candles up to now include a high above the level (a temporary break / wick),
  2. the current M15 candle closes back below the level, and the close before the 3-candle window was below it,
  3. (option) RSI(14) bearish divergence: the probe's high is above the highest high of the 20 candles before it,
     while the highest RSI in the probe window is below the RSI at that earlier high,
  4. entry at the close of that M15 candle (next M1 open). One trade per level per day; minutes 30–1320 of the day.
STOP: above the wick's high + 0.3 × ATR(14, M15).
EXITS: half at T1 = halfway to the nearest opposite level (≥ 1 × M15 ATR away), the rest at T2 = that level;
  exit at once if an M15 candle closes back above the rejected level; otherwise at 16:55 NY.
SKIP (option): a very strong H4 trend against the trade (H4 EMA20 slope over 3 H4 bars ≥ 0.5 × H1 ATR against it).
Variants: base / + H4 filter / + RSI divergence / + both / + both and strength ≥ 2.
Costs Raw and Standard; daily-PnL correlation with v1.2 (independence is what an extra strategy needs).
"""
import numpy as np
import pandas as pd

import tsr.smc as smc
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars
from tsr.features import context_arrays
from tsr.levels import build_levels, day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
STANDARD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
bars = load_bars("XAUUSD")
bars = bars[bars.index >= pd.Timestamp("2016-03-01", tz="UTC")]   # from 2016 so a model can be trained on it
idx = bars.index
lv = build_levels(bars, round_step=25.0)
arr = context_arrays(bars, lv)
day_m1 = lv["day"].to_numpy()
mins_m1 = lv["mins"].to_numpy()

m15 = smc.resample(bars, "15min")
last = idx.searchsorted(pd.DatetimeIndex(m15.close_time), side="left") - 1
o15, h15, l15, c15, a15 = (m15[k].to_numpy() for k in ("open", "high", "low", "close", "atr"))
d = pd.Series(m15.close).diff()
up, dn = d.clip(lower=0), (-d).clip(lower=0)
rsi = (100 - 100 / (1 + up.ewm(alpha=1 / 14, adjust=False).mean() / dn.ewm(alpha=1 / 14, adjust=False).mean())).to_numpy()
day15 = day_m1[np.clip(last, 0, None)]
mins15 = mins_m1[np.clip(last, 0, None)]
ah1 = arr["atr_h1"][np.clip(last, 0, None)]
slope = ((arr["ema20_h4"] - arr["ema20_h4_prev"]) / arr["atr_h1"])[np.clip(last, 0, None)]

# H1 swings for zones
h1 = smc.resample(bars, "1h")
sw = smc.swings(h1, 2)
sw["known_time"] = h1.close_time.to_numpy()[np.minimum(sw.known_at.to_numpy(), len(h1) - 1)]
sw["atr"] = h1.atr.to_numpy()[sw.s.to_numpy()]

days = pd.Index(pd.unique(day15))
first_m1 = pd.Series(np.arange(len(day_m1))).groupby(day_m1).first()
day_start = {dd: idx[first_m1[dd]] for dd in days}
pos15 = pd.Series(np.arange(len(day15))).groupby(day15).apply(lambda x: x.to_numpy())


def day_levels(dd, i0):
    """Merged level list (price, strength) known at the start of trading day dd (i0 = its first M1 bar)."""
    a = arr["atr_h1"][i0]
    if not np.isfinite(a):
        return []
    items = []
    for col, typ in (("pdh", "PD"), ("pdl", "PD"), ("pwh", "PW"), ("pwl", "PW")):
        v = lv[col].iloc[i0]
        if np.isfinite(v):
            items.append((v, typ))
    p0 = bars.close.iloc[i0]
    rng = 3 * (arr["atr_d1"][i0] if np.isfinite(arr["atr_d1"][i0]) else 20 * a)
    for v in np.arange(np.floor((p0 - rng) / 25) * 25, p0 + rng + 25, 25):
        items.append((v, "R25"))
        if v % 50 == 0:
            items.append((v, "R50"))
    t0 = day_start[dd]
    recent = sw[(sw.known_time <= t0) & (sw.known_time > t0 - pd.Timedelta(days=5))]
    pr = recent.price.to_numpy()
    for k, v in enumerate(pr):
        if (np.abs(pr - v) <= 0.25 * a).sum() >= 2:
            items.append((v, "ZONE"))
    items.sort()
    merged = []
    for v, typ in items:
        if merged and v - merged[-1][0][-1] <= 0.25 * a:
            merged[-1][0].append(v)
            merged[-1][1].add(typ)
        else:
            merged.append(([v], {typ}))
    pdpw = {v for v, t in items if t in ("PD", "PW")}
    rounds = {v for v, t in items if t == "R25"}
    out = []
    for vals, typs in merged:
        a_pdpw = [v for v in vals if v in pdpw]
        a_rnd = [v for v in vals if v in rounds]
        price = a_pdpw[0] if a_pdpw else (a_rnd[0] if a_rnd else float(np.mean(vals)))
        out.append((price, len(typs)))
    return out


setups = []
for dd in days:
    i0 = int(first_m1[dd])
    L = day_levels(dd, i0)
    if not L:
        continue
    prices = np.array([p for p, _ in L])
    strength = np.array([s for _, s in L])
    dpos = pos15[dd]
    ts_ = dpos[(mins15[dpos] >= 30) & (mins15[dpos] < 1320)]
    used = set()
    for t in ts_:
        if t < 24 or day15[t - 3] != dd:
            continue
        hi3, lo3 = h15[t - 2:t + 1].max(), l15[t - 2:t + 1].min()
        for side in (-1, 1):
            if side < 0:
                cand = np.flatnonzero((hi3 > prices) & (c15[t] < prices) & (c15[t - 3] < prices))
            else:
                cand = np.flatnonzero((lo3 < prices) & (c15[t] > prices) & (c15[t - 3] > prices))
            cand = [k for k in cand if (k, side) not in used]
            if not cand:
                continue
            k = max(cand, key=lambda j: (strength[j], -abs(prices[j] - (hi3 if side < 0 else lo3))))
            used.add((k, side))
            lvl = prices[k]
            ext = hi3 if side < 0 else lo3
            prev = slice(t - 23, t - 2)
            if side < 0:
                j = t - 23 + int(np.argmax(h15[prev]))
                div = hi3 > h15[prev].max() and np.nanmax(rsi[t - 2:t + 1]) < rsi[j]
            else:
                j = t - 23 + int(np.argmin(l15[prev]))
                div = lo3 < l15[prev].min() and np.nanmin(rsi[t - 2:t + 1]) > rsi[j]
            sl = ext - side * 0.3 * a15[t]
            others = prices[(side * (prices - c15[t]) >= a15[t])]
            if len(others) == 0:
                continue
            t2 = others[np.argmin(np.abs(others - c15[t]))]
            risk = abs(c15[t] - sl)
            if risk <= 0:
                continue
            t1 = (c15[t] + t2) / 2
            # invalidation: first later M15 close back beyond the level (same day)
            later = dpos[dpos > t]
            back = later[c15[later] > lvl] if side < 0 else later[c15[later] < lvl]
            inv_time = m15.close_time.iloc[back[0]] if len(back) else pd.NaT
            setups.append({"ts": idx[last[t]], "side": side, "sl": sl, "partial_r": abs(t1 - c15[t]) / risk,
                           "partial_frac": 0.5, "tp_r": abs(t2 - c15[t]) / risk, "inv_time": inv_time, "day": dd,
                           "level": lvl, "strength": strength[k], "div": div,
                           "against_h4": side * slope[t] <= -0.5, "a15": a15[t]})
S = pd.DataFrame(setups)
fe = day_end_utc(pd.DatetimeIndex(S.day))
inv = pd.DatetimeIndex(S.inv_time)
S["force_exit_ts"] = fe.where(~np.asarray(inv.notna() & (inv < fe)), inv)
S["entry_type"] = "market"
S["period"] = np.where(S.ts < pd.Timestamp("2019-01-01", tz="UTC"), "train-only",
                       np.where(S.ts < pd.Timestamp("2023-01-01", tz="UTC"), "OOS 2019-22", "VALID 2023-25"))
S["i"] = idx.searchsorted(pd.DatetimeIndex(S.ts))
S.to_parquet(config.DATA / "engine" / "klr_setups.parquet")      # used by scripts/false_break_model.py
S = S[S.period != "train-only"].reset_index(drop=True)

v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")
dv = v12.groupby(v12.entry_time.dt.normalize()).r.sum()
variants = {"base (no RSI, no H4 filter)": np.ones(len(S), bool),
            "+ H4 trend filter": ~S.against_h4.to_numpy(),
            "+ RSI divergence": S["div"].to_numpy(),
            "+ both": ~S.against_h4.to_numpy() & S["div"].to_numpy(),
            "+ both, strength ≥ 2": ~S.against_h4.to_numpy() & S["div"].to_numpy() & (S.strength >= 2).to_numpy()}
rows = []
for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
    T = simulate(bars, S[["ts", "side", "entry_type", "sl", "partial_r", "partial_frac", "tp_r", "force_exit_ts"]], cost)
    T = T.join(S[["period"]])
    for name, m in variants.items():
        g_all = T[m & T.filled.to_numpy()]
        for per, g in g_all.groupby("period"):
            de = g.groupby(g.entry_time.dt.normalize()).r.sum()
            both = pd.concat([dv, de], axis=1).fillna(0)
            both = both[(both.index >= g.entry_time.min().normalize()) & (both.index <= g.entry_time.max().normalize())]
            rows.append({"variant": name, "costs": cl, "period": per, "trades": len(g),
                         "per_week": len(g) / ({"OOS 2019-22": 4, "VALID 2023-25": 3}[per] * 52),
                         "win": (g.r > 0).mean(), "avg_r": g.r.mean(), "total_R": g.r.sum(),
                         "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                         "exits": g.reason.value_counts(normalize=True).round(2).to_dict(),
                         "corr_daily_with_v1.2": both.corr().iloc[0, 1]})
R = pd.DataFrame(rows)
yr = None
md = ["# Key Level Rejection — test (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      f"Setups found: {len(S):,} (RSI divergence in {S['div'].mean():.0%}, strong H4 trend against in "
      f"{S.against_h4.mean():.0%}, strength ≥ 2 in {(S.strength >= 2).mean():.0%}).\n",
      R.round(3).to_markdown(index=False)]
(config.REPORTS / "key_level_rejection.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
