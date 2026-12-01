"""Did our reversal tools MISS the strong reversals, or did they catch them but also fire everywhere else?
(user question, 2026-11-25) — gold M5, 2019–2025, minutes 30–1320 of the trading day.

STRONG REVERSAL (defined after the fact): an M5 candle whose high is the highest high of the 48 candles before AND
the 48 after (±4 h), followed within 4 h by a drop of at least 1.5 × H1 ATR from that high (mirror for lows).
TOOLS (each known at that candle's close, or before it):
  LEVEL       the candle trades through / touches a v1.2 level (PD, PW, Asia, H4 high-low) — "a key level is there"
  LEVEL+ROUND same, including $25 round numbers
  SWEEP       our SMC sweep events (swing / equal highs-lows / session levels) on that candle (tsr/engine/events.py)
RECALL    = share of the strong reversals the tool flagged.
PRECISION = share of the tool's candles that turned out to be a strong reversal.
LIFT      = precision ÷ the base rate (share of ALL candles that are strong reversals). Lift 1 = no information.
"""
import numpy as np
import pandas as pd

import tsr.smc as smc
from tsr import calendar as cal_mod
from tsr import config
from tsr.data import load_bars
from tsr.engine.events import Ctx, sweep
from tsr.features import LEVEL_COLS
from tsr.levels import htf_atr

bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal_mod.load())
tf, last = ctx.tf5
h, l, c = tf.high.to_numpy(), tf.low.to_numpy(), tf.close.to_numpy()
li = np.clip(last, 0, None)
a1 = ctx.atr_h1[li]
mins = ctx.mins[li]
yr = bars.index[li].year
ok = (mins >= 30) & (mins < 1320) & np.isfinite(a1) & (yr >= 2019) & (yr <= 2025)
K = 48
hs, ls = pd.Series(h), pd.Series(l)
hi_c = hs.rolling(2 * K + 1, center=True).max().to_numpy()
lo_c = ls.rolling(2 * K + 1, center=True).min().to_numpy()
fut_lo = ls[::-1].rolling(K, min_periods=1).min()[::-1].shift(-1).to_numpy()   # lowest low of the next 48 candles
fut_hi = hs[::-1].rolling(K, min_periods=1).max()[::-1].shift(-1).to_numpy()
top = ok & (h >= hi_c) & (h - fut_lo >= 1.5 * a1)
bot = ok & (l <= lo_c) & (fut_hi - l >= 1.5 * a1)
rev = top | bot
base = rev[ok].mean()

# tools
lvmat = {col: ctx.lv[col].to_numpy()[li] for col in LEVEL_COLS}


def touches(cols):
    m = np.zeros(len(tf), bool)
    for col in cols:
        L = lvmat[col]
        m |= (l <= L) & (h >= L)
    return m


core = [x for x in LEVEL_COLS if not x.startswith("rnd")]
tools = {"LEVEL (PD/PW/Asia/H4 touched)": touches(core), "LEVEL+ROUND ($25 too)": touches(LEVEL_COLS)}
sw = sweep(ctx)
sw_bar = np.zeros(len(tf), bool)
pos = pd.Index(li)
t_of = pd.Series(np.arange(len(tf)), index=li)
m1_to_tf = np.full(len(bars), -1)
m1_to_tf[li] = np.arange(len(tf))
tt = m1_to_tf[sw.i.to_numpy()]
sw_bar[tt[tt >= 0]] = True
tools["SWEEP (our SMC sweeps)"] = sw_bar
tools["any of the above"] = tools["LEVEL+ROUND ($25 too)"] | sw_bar

rows = []
for name, m in tools.items():
    m = m & ok
    for per, yrs in (("OOS 2019-22", (2019, 2022)), ("VALID 2023-25", (2023, 2025))):
        p = ok & (yr >= yrs[0]) & (yr <= yrs[1])
        mm, rr = m & p, rev & p
        rows.append({"tool": name, "period": per, "strong_reversals": int(rr.sum()),
                     "share_of_candles_flagged": mm.sum() / p.sum(),
                     "RECALL (reversals caught)": (mm & rr).sum() / rr.sum(),
                     "PRECISION (flags that reversed)": (mm & rr).sum() / mm.sum(),
                     "base_rate": rr.sum() / p.sum(),
                     "LIFT": ((mm & rr).sum() / mm.sum()) / (rr.sum() / p.sum())})
R = pd.DataFrame(rows)
per_day = rev[ok].sum() / (7 * 258)
md = ["# Strong reversals: recall and precision of our tools (gold M5, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      f"Strong reversals: {int(rev[ok].sum()):,} (≈ {per_day:.1f} per trading day); base rate {base:.2%} of M5 candles.\n",
      R.round(4).to_markdown(index=False)]
(config.REPORTS / "reversal_recall_precision.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))

# ---- fair baseline: among candles that push to a NEW 4-hour extreme (prior 48 candles), does a level / sweep there
#      make a strong reversal more likely than at extremes without one?
prev_hi = hs.shift(1).rolling(K).max().to_numpy()
prev_lo = ls.shift(1).rolling(K).min().to_numpy()
new_ext = ok & ((h > prev_hi) | (l < prev_lo))
rows2 = []
for name, m in tools.items():
    for per, yrs in (("OOS 2019-22", (2019, 2022)), ("VALID 2023-25", (2023, 2025))):
        p = new_ext & (yr >= yrs[0]) & (yr <= yrs[1])
        a, b = p & m, p & ~m
        rows2.append({"tool": name, "period": per, "new-extreme candles": int(p.sum()),
                      "reversal rate WITH tool": rev[a].mean(), "reversal rate WITHOUT": rev[b].mean(),
                      "ratio": rev[a].mean() / rev[b].mean(), "share of reversals at new extremes": (rev & p).sum() / (rev & ok & (yr >= yrs[0]) & (yr <= yrs[1])).sum()})
R2 = pd.DataFrame(rows2)
md += ["\n## Fair comparison: only candles that make a new 4-hour high / low\n", R2.round(4).to_markdown(index=False)]
(config.REPORTS / "reversal_recall_precision.md").write_text("\n".join(md), encoding="utf-8")
print(R2.round(4).to_string())
