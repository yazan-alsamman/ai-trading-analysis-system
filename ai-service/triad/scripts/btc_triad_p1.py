"""BTC-TRIAD Phase 1: rule-candidate screen (no model), horizon hours → 3 days (user's choice 2026-12-08).

Decisions at each H1 close (UTC), market entry on the next M1 bar. Stop = s × D1 ATR(14, completed UTC days),
no TP (or TP 2R), forced exit after `hold` hours. Costs: BTC spread ×1.5 (pre-2022 zero spreads imputed at
0.15% of price by load_bars) + swap placeholder long −30%/yr, short −10%/yr per night (old BTC study assumption).
Placebo: random H1 times in the same period, SAME side mix, same exits (= what BTC drift alone gives).
Design 2017–2021, test 2022–2025. The lockbox (≥ 2026-01-10) is never loaded.
Usage: python scripts/btc_triad_p1.py
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

SWAP_L, SWAP_S = -30.0, -10.0
RNG = np.random.default_rng(7)
bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]

# ---------- H1 and D1 frames (causal) ----------
h = bars.resample("1h", label="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
h["ts"] = h.index + pd.Timedelta(minutes=59)          # signal bar = last M1 of the hour (or earlier if missing)
last_m1 = bars.index[bars.index.searchsorted(h.ts, side="right") - 1]
h["ts"] = last_m1
d = bars.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
pc = d.close.shift()
tr = np.maximum(d.high - d.low, np.maximum((d.high - pc).abs(), (d.low - pc).abs()))
d["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
d["ema20"] = d.close.ewm(span=20, adjust=False).mean()
d["ema50"] = d.close.ewm(span=50, adjust=False).mean()
prev = d.shift(1)                                      # yesterday's completed values, known all of today
day = h.index.floor("1D")
P = prev.reindex(day)
P.index = h.index
h["atr"], h["pdh"], h["pdl"], h["prange"] = P.atr, P.high, P.low, P.high - P.low
h["up"] = (P.close > P.ema20) & (P.ema20 > P.ema50)
h["dn"] = (P.close < P.ema20) & (P.ema20 < P.ema50)
wk = h.index.to_period("W-SUN")
w = h.groupby(wk).agg(wh=("high", "max"), wl=("low", "min"))
wprev = w.shift(1).reindex(wk)
h["pwh"], h["pwl"] = wprev.wh.to_numpy(), wprev.wl.to_numpy()
# Monday (UTC) range, active Tue–Sun of the same week
mon = h[h.index.day_of_week == 0]
mr = mon.groupby(mon.index.to_period("W-SUN")).agg(mh=("high", "max"), ml=("low", "min")).reindex(wk)
h["mh"], h["ml"] = mr.mh.to_numpy(), mr.ml.to_numpy()
h.loc[h.index.day_of_week == 0, ["mh", "ml"]] = np.nan
h["hi24"] = h.high.rolling(24).max().shift(1)
h["lo24"] = h.low.rolling(24).min().shift(1)
h["hi7d"] = h.high.rolling(168).max().shift(1)
h["lo7d"] = h.low.rolling(168).min().shift(1)
h["ph"], h["pl"], h["pcl"] = h.high.shift(1), h.low.shift(1), h.close.shift(1)
h["mv4"] = h.close - h.close.shift(4)
h = h.dropna(subset=["atr"])
c, o_, hi, lo, A = h.close, h.open, h.high, h.low, h.atr
bull, bear = c > o_, c < o_


def first_cross(long_cond: pd.Series, short_cond: pd.Series, key) -> pd.Series:
    """+1/−1 on the first hour of each `key` group where the condition turns on (one per side per group)."""
    s = pd.Series(0, index=h.index)
    for side, cond in ((1, long_cond), (-1, short_cond)):
        cond = cond.fillna(False)
        first = cond & ~cond.groupby(key).cummax().groupby(key).shift(1, fill_value=False)
        s[first & (s == 0)] = side
    return s


ukey = h.index.floor("1D")
wkey = h.index.to_period("W-SUN")
FAM = {
    # LEVELS-B
    "L_PD": first_cross(c > h.pdh, c < h.pdl, ukey),
    "L_PW": first_cross(c > h.pwh, c < h.pwl, wkey),
    "L_MON": first_cross(c > h.mh, c < h.ml, wkey),
    "L_PD_FAIL": first_cross((lo < h.pdl) & (c > h.pdl) & bull, (hi > h.pdh) & (c < h.pdh) & bear, ukey),  # sweep + reclaim
    # TREND-B: pullback in a D1 trend + confirmation candle (close beyond previous H1 high/low)
    "T_PB": first_cross(h.up & (h.hi24 - lo >= 0.5 * A) & bull & (c > h.ph),
                        h.dn & (hi - h.lo24 >= 0.5 * A) & bear & (c < h.pl), ukey),
    "T_PB_DEEP": first_cross(h.up & (h.hi24 - lo >= 0.8 * A) & bull & (c > h.ph),
                             h.dn & (hi - h.lo24 >= 0.8 * A) & bear & (c < h.pl), ukey),
    # SWARM-B families
    "S_IMPULSE": first_cross((hi - lo >= 0.35 * A) & (c - lo >= 0.75 * (hi - lo)),
                             (hi - lo >= 0.35 * A) & (hi - c >= 0.75 * (hi - lo)), ukey),
    "S_COMPRESS": first_cross((h.prange < 0.6 * A) & (c > h.pdh), (h.prange < 0.6 * A) & (c < h.pdl), ukey),
    "S_DAYEXT7": first_cross(c > h.hi7d, c < h.lo7d, ukey),
    "S_FADE": first_cross((h.mv4 <= -0.8 * A) & bull, (h.mv4 >= 0.8 * A) & bear, ukey),
}

EXITS = [dict(s=s, hold=hd, tp=tp) for s, hd, tp in itertools.product([0.5, 1.0], [24, 72], [np.nan, 2.0])]


def run(ts, side, atr, ex, fam):
    o = pd.DataFrame({"ts": ts, "side": side.astype(int), "entry_type": "market", "sl_dist": ex["s"] * atr,
                      "tp_r": ex["tp"], "force_exit_ts": ts + pd.Timedelta(hours=ex["hold"]), "family": fam})
    t = simulate(bars, o, cost)
    t = t[t.filled]
    t = apply_swap(t, SWAP_L, SWAP_S)
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t["cost_r"] = spr / t.risk
    t["gross"] = t.r + t.cost_r + t.swap_r
    return t


def per(t):
    return np.where(t.entry_time < pd.Timestamp("2022-01-01", tz="UTC"), "design", "test")


rows, yrows = [], []
for fam, sig in FAM.items():
    m = sig != 0
    ts, side, atr = h.ts[m], sig[m].to_numpy(), A[m].to_numpy()
    # placebo: 3× random H1 times within the same calendar year, same side as the real signal
    yrs = h.index.year
    pidx = []
    for y, n in pd.Series(h.index[m].year).value_counts().items():
        pool = np.flatnonzero(yrs == y)
        pidx.append(RNG.choice(pool, 3 * n, replace=True))
    pidx = np.concatenate(pidx)
    pside = RNG.choice(side, len(pidx))
    for ex in EXITS:
        lab = f"s{ex['s']}/h{ex['hold']}/{'tp2' if ex['tp'] == 2 else 'noTP'}"
        t = run(ts, side, atr, ex, fam)
        pl = run(h.ts.iloc[pidx], pside, A.iloc[pidx].to_numpy(), ex, "PLACEBO")
        t["per"], pl["per"] = per(t), per(pl)
        for p in ("design", "test"):
            g, q = t[t.per == p], pl[pl.per == p]
            if len(g) < 10:
                continue
            rows.append({"family": fam, "exit": lab, "period": p, "n": len(g), "long%": round(100 * (g.side > 0).mean()),
                         "R": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                         "gross": g.gross.mean(), "cost": g.cost_r.mean(), "swap": g.swap_r.mean(),
                         "plc_R": q.r.mean(), "excess": g.r.mean() - q.r.mean(),
                         "R_long": g.r[g.side > 0].mean(), "R_short": g.r[g.side < 0].mean()})
        t["year"] = t.entry_time.dt.year
        pl["year"] = pl.entry_time.dt.year
        yy = pd.DataFrame({"R": t.groupby("year").r.mean(), "plc": pl.groupby("year").r.mean()})
        yy["family"], yy["exit"] = fam, lab
        yrows.append(yy.reset_index())
    print(fam, "done", m.sum())

res = pd.DataFrame(rows)
yr = pd.concat(yrows)
yr["ex"] = yr.R - yr.plc
w = res.pivot_table(index=["family", "exit"], columns="period", values=["n", "R", "t", "excess", "R_long", "R_short"])
w.columns = [f"{a}_{b}" for a, b in w.columns]
tyrs = yr[yr.year.between(2022, 2025)].groupby(["family", "exit"]).agg(test_yrs_pos=("R", lambda x: int((x > 0).sum())),
                                                                       test_yrs_beat_plc=("ex", lambda x: int((x > 0).sum())))
w = w.join(tyrs)
w["SCREEN_PASS"] = (w.R_design > 0) & (w.R_test > 0) & (w.excess_design > 0) & (w.excess_test > 0) & (w.test_yrs_pos >= 3)
w = w.sort_values("t_test", ascending=False)
fam_sum = res.groupby(["family", "period"]).agg(cfg=("R", "size"), meanR=("R", "mean"), meanExcess=("excess", "mean"),
                                                cost=("cost", "mean"), swap=("swap", "mean")).unstack("period").round(3)
out = config.REPORTS / "btc_triad_p1.md"
md = ["# BTC-TRIAD Phase 1: rule-candidate screen (no model)\n",
      "Horizon hours → 3 days. Stop s×D1 ATR, exit after hold hours (no TP or TP 2R). Spread ×1.5, swap long −30% / short −10% per yr "
      "(PLACEHOLDER until the real FxPro swap is known). Placebo = random H1 times, same year, same side mix, same exits. "
      "Design 2017–21, test 2022–25. Lockbox untouched.\n",
      "SCREEN_PASS = R>0 and beats placebo in both periods, and ≥3 of 4 test years positive. This is a screen, not a verdict.\n",
      "## Family summary\n", fam_sum.to_markdown(),
      f"\n## Configs passing the screen ({int(w.SCREEN_PASS.sum())} of {len(w)})\n", w[w.SCREEN_PASS].round(3).to_markdown(),
      "\n## All configs (sorted by test t)\n", w.round(3).to_markdown(),
      "\n## Per year (R / placebo), best exit per family by test t\n"]
best = w.reset_index().sort_values("t_test", ascending=False).drop_duplicates("family")[["family", "exit"]]
yb = yr.merge(best, on=["family", "exit"])
md.append(yb.pivot_table(index="year", columns="family", values="ex").round(3).to_markdown())
out.write_text("\n".join(md), encoding="utf-8")
res.to_csv(config.REPORTS / "btc_triad_p1_rows.csv", index=False)
print(fam_sum.to_string())
print(w[w.SCREEN_PASS].round(3).to_string())
print(yb.pivot_table(index="year", columns="family", values="ex").round(3).to_string())
