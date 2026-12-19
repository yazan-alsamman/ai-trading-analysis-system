"""BTC-TRIAD Phase 4: invented second-brain ideas I1–I10 (registration in docs/BTC_TRIAD.md).
Each idea × 2 exits, placebo (random H1 times, same year + side mix), correlation with BREAKOUT-B daily R.
Design 2017–21, test 2022–25. Lockbox never loaded.
Usage: python scripts/btc_triad_p4.py
"""
import numpy as np
import pandas as pd

from tsr import btc_triad as bt
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]
h = bt.h1_frame(bars)
h = h[h.index < pd.Timestamp("2026-01-01", tz="UTC")]
fam = bt.families(h)
RNG = np.random.default_rng(31)
TEST0 = pd.Timestamp("2022-01-01", tz="UTC")
c, o_, A = h.close, h.open, h.atr
hr, dow = h.index.hour, h.index.day_of_week
uk = h.index.floor("1D")


def once_per_day(sig: pd.Series) -> pd.Series:
    nz = sig[sig != 0]
    first = ~pd.Series(nz.index.floor("1D"), index=nz.index).duplicated()
    out = pd.Series(0, index=sig.index)
    out[nz.index[first.to_numpy()]] = nz[first.to_numpy()]
    return out


def at(mask, side) -> pd.Series:
    return pd.Series(np.where(mask, side, 0), index=h.index).fillna(0).astype(int)


# reference closes
fri21 = c[(dow == 4) & (hr == 21)]
fri21 = fri21.reindex(h.index, method="ffill")
wk_move = c - fri21
day_open = o_.groupby(uk).transform("first")
mon00 = o_[(dow == 0) & (hr == 0)].reindex(h.index, method="ffill")
d = h.groupby(uk).agg(hi=("high", "max"), lo=("low", "min"), cl=("close", "last"), op=("open", "first"))
d["atr"] = h.atr.groupby(uk).first()
loc = (d.cl - d.lo) / (d.hi - d.lo)
big = (d.hi - d.lo) > 1.8 * d.atr
dsig = np.select([big & (loc >= 0.8), big & (loc <= 0.2)], [1, -1], 0)
dsig = pd.Series(dsig, index=d.index)
up = np.sign(d.cl - d.op)
streak = up.groupby((up != up.shift()).cumsum()).cumcount() + 1
ssig = pd.Series(np.where(streak >= 5, -up, 0), index=d.index)
last_hour_of_day = hr == 23
day_sig_big = dsig.reindex(uk).to_numpy()
day_sig_streak = ssig.reindex(uk).to_numpy()
box_hi = h.high.rolling(72).max().shift(1)
box_lo = h.low.rolling(72).min().shift(1)
tight = (box_hi - box_lo) < 0.8 * A
next_day = h.index + pd.Timedelta(days=1)
last_dom = next_day.month != h.index.month
last_fri = (dow == 4) & ((h.index + pd.Timedelta(days=7)).month != h.index.month)
ny = h.index.tz_convert("America/New_York")
body = c - o_
spike = ((hr >= 20) & (hr <= 23)) | (dow >= 5)

IDEAS = {
    "I1_WEEKEND_FADE": at((dow == 6) & (hr == 23) & (wk_move.abs() > 0.5 * A), -np.sign(wk_move)),
    "I2_WEEKEND_FOLLOW": at((dow == 6) & (hr == 23) & (wk_move.abs() > 0.5 * A), np.sign(wk_move)),
    "I3_USOPEN_FOLLOW": at((ny.hour == 9) & (ny.day_of_week < 5) & (body.abs() > 0.25 * A), np.sign(body)),
    "I4_ASIA_UNDO": at((hr == 12) & ((c - day_open).abs() > 0.5 * A), -np.sign(c - day_open)),
    "I5_BIGDAY_CLOSE": at(last_hour_of_day & (day_sig_big != 0), day_sig_big),
    "I6_BOX_WAKE": once_per_day(at(tight & ((c > box_hi) | (c < box_lo)), np.where(c > box_hi, 1, -1))),
    "I7_STREAK_FADE": at(last_hour_of_day & (day_sig_streak != 0), day_sig_streak),
    "I8_TURN_OF_MONTH": at(last_dom & (hr == 23), 1),
    "I9_EXPIRY_UNWIND": at(last_fri & (hr == 16) & ((c - mon00).abs() > 0.5 * A), -np.sign(c - mon00)),
    "I10_THIN_SPIKE_FADE": once_per_day(at(spike & (body.abs() > 0.4 * A), -np.sign(body))),
}
EXITS = {"E1 s0.5/72h": (0.5, 72), "E2 s1.0/24h": (1.0, 24)}


def sim(idx, side, stop, hold):
    x = h.iloc[idx]
    od = pd.DataFrame({"ts": x.ts.to_numpy(), "side": np.asarray(side).astype(int), "entry_type": "market",
                       "sl_dist": stop * x.atr.to_numpy(), "tp_r": np.nan,
                       "force_exit_ts": x.ts.to_numpy() + pd.Timedelta(hours=hold)})
    t = simulate(bars, od, cost)
    t = t[t.filled]
    return apply_swap(t, bt.SWAP_L, bt.SWAP_S)


def daily(t):
    return t.groupby(t.exit_time.dt.floor("1D")).r.sum()


# BREAKOUT-B (frozen P3 version, uncapped is enough for correlation)
s = fam["S_DAYEXT7"].where(fam["S_DAYEXT7"] != 0, fam["L_PW"])
g = ((s > 0) & (h.dclose > h.dema50)) | ((s < 0) & (h.dclose < h.dema50))
s = once_per_day(s.where(g, 0))  # first per day (either side; close enough for a correlation reference)
bi = np.flatnonzero(s.to_numpy() != 0)
bo = daily(sim(bi, s.to_numpy()[bi], 0.5, 72))
days = pd.date_range("2017-02-01", "2025-12-31", freq="D", tz="UTC")
bo = bo.reindex(days, fill_value=0)

years = h.index.year
pools = {y: np.flatnonzero(years == y) for y in np.unique(years)}
rows, yrows = [], []
for name, sig in IDEAS.items():
    idx = np.flatnonzero(sig.to_numpy() != 0)
    side = sig.to_numpy()[idx]
    for ex, (stop, hold) in EXITS.items():
        t = sim(idx, side, stop, hold)
        t["per"] = np.where(t.entry_time < TEST0, "design", "test")
        yc = pd.Series(years[idx]).value_counts()
        R = 300
        pidx = np.concatenate([RNG.choice(pools[y], n * R) for y, n in yc.items()])
        rep = np.concatenate([np.tile(np.arange(R), n) for y, n in yc.items()])
        pside = RNG.choice(side, len(pidx))
        pt = sim(pidx, pside, stop, hold)
        pt["rep"] = rep[pt.index.to_numpy()]
        pt["per"] = np.where(pt.entry_time < TEST0, "design", "test")
        dr = daily(t).reindex(days, fill_value=0)
        row = {"idea": name, "exit": ex, "corr_BO": dr.corr(bo)}
        for p in ("design", "test"):
            gg = t[t.per == p]
            q = pt[pt.per == p].groupby("rep").r.mean()
            row[f"n_{p}"] = len(gg)
            row[f"R_{p}"] = gg.r.mean()
            row[f"t_{p}"] = gg.r.mean() / gg.r.std(ddof=1) * np.sqrt(len(gg)) if len(gg) > 2 else np.nan
            row[f"q90_{p}"], row[f"q95_{p}"] = q.quantile(0.90), q.quantile(0.95)
        yr = t[t.per == "test"].groupby(t.entry_time.dt.year).r.mean()
        row["test_yrs_pos"] = int((yr > 0).sum())
        row["long%"] = round(100 * (side > 0).mean())
        row["PASS"] = (row["R_design"] > 0) and (row["R_design"] > row["q90_design"]) and (row["R_test"] > 0) and \
                      (row["R_test"] > row["q95_test"]) and (row["test_yrs_pos"] >= 3) and (row["corr_BO"] < 0.3)
        rows.append(row)
        yy = t.groupby(t.entry_time.dt.year).r.mean().rename(f"{name} {ex[:2]}")
        yrows.append(yy)
        print(name, ex, round(row["R_design"], 3), round(row["R_test"], 3), row["PASS"])

res = pd.DataFrame(rows)
cols = ["idea", "exit", "long%", "n_design", "R_design", "t_design", "q90_design", "n_test", "R_test", "t_test", "q95_test",
        "test_yrs_pos", "corr_BO", "PASS"]
md = ["# BTC-TRIAD Phase 4: invented second-brain ideas\n",
      "Registered in docs/BTC_TRIAD.md before the run. Costs spread ×1.5 + swap placeholder. Lockbox untouched.\n",
      f"## Registered result: {int(res.PASS.sum())} of {len(res)} cells PASS\n",
      res[cols].round(3).to_markdown(index=False), "\n## R per year\n", pd.concat(yrows, axis=1).T.round(3).to_markdown()]
(config.REPORTS / "btc_triad_p4.md").write_text("\n".join(md), encoding="utf-8")
print(res[cols].round(3).to_string())
