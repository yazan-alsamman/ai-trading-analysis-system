"""Multi-timeframe trend system (user idea) — direction screen on gold. Closed bars only.

HTF (H4) trend, two definitions:
  STRUCT  last two known H4 swing highs AND lows rising (HH+HL) = up; both falling (LH+LL) = down (swings n=2)
  EMA     H4 EMA20 rising / falling over the last 3 H4 bars
MTF (H1) levels: last known H1 swing high / low (n=3), the previous day's high / low, and H1 TREND LINES through the
  last two known swing lows (rising, for uptrends) or swing highs (falling, for downtrends), projected forward.
LTF (M15) entries, decided at the M15 close:
  BOUNCE  the bar trades into the level (within 0.1 H1 ATR) and closes back on the trend side, in the trend's colour
          (a confirmed rejection) → trade with the trend
  BREAK   the bar closes through the level in the trend's direction (previous close on the other side) → with the trend
Contrast rows: the same patterns AGAINST the HTF trend. One event per level per day. Random ≈ 0.50, v1.2 ≈ 0.55.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.levels import build_levels, htf_atr
from tsr.smc import _known_series, resample, swings

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
idx = bars.index


def last_two(tf: pd.DataFrame, sw: pd.DataFrame, kind: str):
    """For each TF bar: the last two known swings of `kind` (prices and bar positions)."""
    x = sw[sw.kind == kind].sort_values("known_at").reset_index(drop=True)
    j = np.searchsorted(x.known_at.to_numpy(), np.arange(len(tf)), side="right") - 1
    p2 = np.where(j >= 0, x.price.to_numpy()[np.clip(j, 0, None)], np.nan)
    s2 = np.where(j >= 0, x.s.to_numpy()[np.clip(j, 0, None)], -1)
    p1 = np.where(j >= 1, x.price.to_numpy()[np.clip(j - 1, 0, None)], np.nan)
    s1 = np.where(j >= 1, x.s.to_numpy()[np.clip(j - 1, 0, None)], -1)
    return p1, s1, p2, s2


# ---- HTF trend on H4
h4 = resample(bars, "4h")
sw4 = swings(h4, 2)
hp1, _, hp2, _ = last_two(h4, sw4, "H")
lp1, _, lp2, _ = last_two(h4, sw4, "L")
struct4 = np.select([(hp2 > hp1) & (lp2 > lp1), (hp2 < hp1) & (lp2 < lp1)], [1, -1], 0)
e20 = h4.close.ewm(span=20, adjust=False).mean().to_numpy()
ema4 = np.sign(e20 - np.r_[np.full(3, np.nan), e20[:-3]])

# ---- MTF levels on H1
h1 = resample(bars, "1h")
sw1 = swings(h1, 3)
sh1, sh1_bar = _known_series(len(h1), sw1, "H")
sl1, sl1_bar = _known_series(len(h1), sw1, "L")
lp1_, ls1_, lp2_, ls2_ = last_two(h1, sw1, "L")
hp1_, hs1_, hp2_, hs2_ = last_two(h1, sw1, "H")

# ---- LTF bars (M15), mapped to the last COMPLETED H1 / H4 bar
m15 = resample(bars, "15min")
li = idx.searchsorted(pd.DatetimeIndex(m15.close_time), side="left") - 1
ok = (li > 0) & (li < len(bars) - 2)
m15, li = m15[ok], li[ok]
k1 = pd.DatetimeIndex(h1.close_time).searchsorted(pd.DatetimeIndex(m15.close_time), side="right") - 1
k4 = pd.DatetimeIndex(h4.close_time).searchsorted(pd.DatetimeIndex(m15.close_time), side="right") - 1
v = (k1 >= 0) & (k4 >= 0)
m15, li, k1, k4 = m15[v], li[v], k1[v], k4[v]
o15, h15, l15, c15 = (m15[k].to_numpy() for k in ("open", "high", "low", "close"))
cprev = np.r_[c15[0], c15[:-1]]
a1 = atr[li]
tol = 0.1 * a1
d15 = day[li]
TREND = {"STRUCT": struct4[k4], "EMA": ema4[k4]}

# trend lines evaluated at the current H1 position (bars since the anchor swing; slightly ahead of the last closed bar)
pos = k1 + 1.0
up_slope = (lp2_[k1] - lp1_[k1]) / np.maximum(ls2_[k1] - ls1_[k1], 1)
tl_up = np.where((lp2_[k1] > lp1_[k1]) & (ls1_[k1] >= 0), lp2_[k1] + up_slope * (pos - ls2_[k1]), np.nan)
dn_slope = (hp2_[k1] - hp1_[k1]) / np.maximum(hs2_[k1] - hs1_[k1], 1)
tl_dn = np.where((hp2_[k1] < hp1_[k1]) & (hs1_[k1] >= 0), hp2_[k1] + dn_slope * (pos - hs2_[k1]), np.nan)

# support / resistance per side: (support for longs, resistance for shorts) for bounces; (resistance, support) for breaks
LEVELS = {
    "H1 swing": (sl1[k1], sh1[k1], sh1[k1], sl1[k1], sl1_bar[k1], sh1_bar[k1]),
    "prev-day H/L": (lv["pdl"].to_numpy()[li], lv["pdh"].to_numpy()[li], lv["pdh"].to_numpy()[li], lv["pdl"].to_numpy()[li],
                     d15, d15),
    "H1 trend line": (tl_up, tl_dn, None, None, ls2_[k1], hs2_[k1]),
}
SIG = {}


def add(name, mask, side, key):
    df = pd.DataFrame({"i": li[mask], "s": side[mask] if np.ndim(side) else side, "k": key[mask], "d": d15[mask]})
    df = df.drop_duplicates(["d", "k", "s"])
    SIG[name] = (df.i.to_numpy(), df.s.to_numpy())


for tname, tr in TREND.items():
    for lname, (sup, res, brk_up, brk_dn, key_l, key_h) in LEVELS.items():
        # BOUNCE: long from support in an uptrend; short from resistance in a downtrend (confirmed rejection candle)
        bl = np.isfinite(sup) & (l15 <= sup + tol) & (c15 > sup) & (c15 > o15)
        bs = np.isfinite(res) & (h15 >= res - tol) & (c15 < res) & (c15 < o15)
        for rel, sgn in (("WITH trend", 1), ("AGAINST trend (contrast)", -1)):
            m_l = bl & (tr == sgn)
            m_s = bs & (tr == -sgn)
            mask = m_l | m_s
            side = np.where(m_l, 1, -1)
            key = np.where(m_l, key_l, key_h)
            add(f"BOUNCE {lname} | {tname} | {rel}", mask, side, key)
        if brk_up is not None:
            bu = np.isfinite(brk_up) & (cprev <= brk_up) & (c15 > brk_up)
            bd = np.isfinite(brk_dn) & (cprev >= brk_dn) & (c15 < brk_dn)
            for rel, sgn in (("WITH trend", 1), ("AGAINST trend (contrast)", -1)):
                m_u = bu & (tr == sgn)
                m_d = bd & (tr == -sgn)
                add(f"BREAK {lname} | {tname} | {rel}", m_u | m_d, np.where(m_u, 1, -1), np.where(m_u, key_h, key_l))
    # trend-line BREAK = the line fails (a break against the line's trend)
    tb_dn = np.isfinite(tl_up) & (cprev >= tl_up) & (c15 < tl_up)
    tb_up = np.isfinite(tl_dn) & (cprev <= tl_dn) & (c15 > tl_dn)
    add(f"TRENDLINE BROKEN → follow the break | {tname} | any", tb_dn | tb_up, np.where(tb_up, 1, -1),
        np.where(tb_up, hs2_[k1], ls2_[k1]))

vp = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
vp = vp[vp.p_raw >= vp.loc[vp.period == "OOS 2019-22", "p_raw"].quantile(0.95)]
SIG["(ref) v1.2 picks"] = (vp.sig_i.to_numpy(), vp.side.to_numpy())
rng = np.random.default_rng(1)
pool = np.flatnonzero((mins >= 30) & (mins < 22 * 60) & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["(ref) RANDOM"] = (ri, rng.choice([-1, 1], len(ri)))
drift = np.nanmean(scan(bars, ri + 1, np.ones(len(ri)), atr[ri], max_bars=1440)[0], axis=0)

rows = []
for name, (si, side) in SIG.items():
    si, side = np.asarray(si, dtype=int), np.asarray(side, dtype=int)
    k = (si >= 0) & (si < len(bars) - 2) & (side != 0)
    si, side = si[k], side[k]
    k = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    for per, m in (("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        if m.sum() < 30:
            continue
        s = summarize(scan(bars, si[m] + 1, side[m], atr[si[m]], max_bars=1440), drift, side[m])
        rows.append({"signal": name, "period": per, "per_day": m.sum() / (1040 if per == "2019-22" else 790),
                     **{kk: s[kk] for kk in ("n", "+0.5_before_-0.5", "+1_before_-1", "+2_before_-2", "drift_240m",
                                             "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_day", "+0.5_before_-0.5", "+1_before_-1", "+2_before_-2",
                                             "drift_240m", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_+1"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_+1", ascending=False)
md = ["# Multi-timeframe trend system — direction screen (gold)\n",
      "H4 trend → H1 levels / trend lines → M15 confirmed bounce or break. Random ≈ 0.50, v1.2 ≈ 0.55.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "mtf_screen.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
