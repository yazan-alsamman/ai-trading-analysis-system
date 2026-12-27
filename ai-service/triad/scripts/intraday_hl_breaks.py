"""Do breaks of the day's OWN high / low (formed during the current trading day) matter? (gold, dev data)

1. v1.2 picks split by level group (PD, PW, ASIA, H4, ROUND) — which levels v1.2's edge comes from.
2. New event, rules fixed before running: the trading day's running high (low) since 18:00 NY that is at least
   AGE minutes old (30 or 120), first M1 close above (below) it, from 60 min after the open; re-armed when a new
   high (low) has aged again. Side = break direction. Raw (no model). Compared with raw PD and H4 breaks:
   - scalp view: +0.5 ATR before −0.5 ATR, and +1 before −1 (H1 ATR, from the next open; random ≈ 0.50)
   - intraday view: Template A (v1.2 exits) gross and net R.
Periods: OOS 2019–22, VALID 2023–25.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.label import template_a
from tsr.excursion import scan

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal, gi["round_step"])
h, l, c = ctx.h, ctx.l, ctx.c
year = bars.index.year.to_numpy()

# ---------------- 1. v1.2 picks by group
t0, X0 = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p0, _ = pl.walk_forward(t0, X0)
t0["p_raw"] = p0
ref = p0[(t0.period == "OOS 2019-22").to_numpy() & np.isfinite(p0)]
pct = 100 * (1 - np.searchsorted(np.sort(ref), t0.p_raw.to_numpy(), side="right") / len(ref))
sel = t0[(pct <= 5) & (t0.period != "train-only")]
by_group = sel.groupby(["period", "group"]).agg(picks=("r", "size"), avg_r=("r", "mean")).reset_index()
allg = t0[t0.period != "train-only"].groupby(["period", "group"]).agg(all_breaks=("r", "size"), all_avg_r=("r", "mean"),
                                                                      gross_avg_r=("r_gross", "mean")).reset_index()
by_group = allg.merge(by_group, on=["period", "group"], how="left")


# ---------------- 2. running day high / low breaks
def day_hl_breaks(age):
    out = []
    mins, day = ctx.mins, ctx.day
    hi = lo = np.nan
    hi_t = lo_t = -1
    cur = None
    for k in range(len(bars)):
        if day[k] != cur:
            cur, hi, lo, hi_t, lo_t = day[k], h[k], l[k], k, k
            continue
        if mins[k] >= 60 and mins[k] < 1320:
            if k - hi_t >= age and c[k] > hi:
                out.append((k, 1))
            if k - lo_t >= age and c[k] < lo:
                out.append((k, -1))
        if h[k] > hi:
            hi, hi_t = h[k], k
        if l[k] < lo:
            lo, lo_t = l[k], k
    return pd.DataFrame(out, columns=["i", "side"])


def evaluate(name, i, side):
    i, side = np.asarray(i), np.asarray(side)
    ok = np.isfinite(ctx.atr_h1[i]) & (year[i] >= 2019) & (i < len(bars) - 1500)
    i, side = i[ok], side[ok]
    first = scan(bars, i + 1, side, ctx.atr_h1[i], max_bars=1440)[3]
    t = template_a(bars, cal, RAW, i, side, ctx.atr_h1, ctx.day)
    rows = []
    for per, yrs in (("OOS 2019-22", range(2019, 2023)), ("VALID 2023-25", range(2023, 2026))):
        m = np.isin(year[i], list(yrs))
        f05, f1 = first[m, 0], first[m, 1]
        tt = t[m & t.filled.to_numpy()]
        rows.append({"event": name, "period": per, "events": int(m.sum()),
                     "per_day": m.sum() / (len(yrs) * 258),
                     "+0.5_before_-0.5": (f05[f05 >= 0] == 1).mean(), "+1_before_-1": (f1[f1 >= 0] == 1).mean(),
                     "templateA_gross_r": tt.r_gross.mean(), "templateA_net_r": tt.r.mean()})
    return rows


res = []
for age in (30, 120):
    e = day_hl_breaks(age)
    res += evaluate(f"day high/low break (level ≥{age} min old)", e.i, e.side)
lv = all_events(ctx, ["LEVEL"])
for g in ("PD", "H4", "ASIA"):
    e = lv[lv.type == f"{g}_break"]
    res += evaluate(f"{g} break (raw, reference)", e.i, e.side)
# random baseline (long and short mixed)
rng = np.random.default_rng(3)
ri = rng.choice(np.flatnonzero((ctx.mins >= 60) & (ctx.mins < 1320)), 40000, replace=False)
res += evaluate("RANDOM minutes (baseline)", np.sort(ri), rng.choice([-1, 1], 40000))
R = pd.DataFrame(res)
md = ["# Breaks of the day's own high / low vs v1.2 levels (gold)\n", __doc__.replace("\n", "  \n"),
      "## 1. v1.2: all breaks vs model picks (top 5%), by level group\n", by_group.round(3).to_markdown(index=False),
      "\n## 2. Raw break events (no model)\n", R.round(3).to_markdown(index=False)]
(config.REPORTS / "intraday_hl_breaks.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
