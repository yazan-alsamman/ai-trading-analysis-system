"""SWEEP CONDITIONS MAP (reports/sweep_map.md). Descriptive, rule for "found" FIXED before running (2026-11-28).

Question (user): after a level's liquidity is swept (wick beyond, close back inside), is there a subset of sweeps where the
rejection is worth a trade? Earlier stats (reports/level_sweep_stats.md) used M1 only; here the sweep CANDLE timeframe is a
dimension.

Sweep:
- a candle of timeframe TF ∈ {M1, M5, M15, H1} (clock-aligned, built from M1) whose high goes above an upper level L and
  whose close is below it (the mirror for lower levels);
- levels: PD (PDH/PDL), PW (PWH/PWL), ASIA (Asia session high/low);
- the candle closes between 02:00 and 14:00 NY;
- first sweep per level, per TF, per trading day.

Trade-like outcome (gross, then net):
- entry at the next M1 open after the sweep candle's close (buys pay the effective spread);
- stop = the sweep candle's extreme + 0.05 × H1 ATR;
- target = 1 × H1 ATR from the entry;
- else exit at the trading-day end;
- R = P&L ÷ stop distance; net R subtracts GOLD_FXPRO_RAW cost ÷ stop distance;
- also P(target first) and the break-even win rate d / (1 + d), with d = stop distance in ATR.

Conditions (bucket edges fixed now):
- level: PD / PW / ASIA;
- session: LDN (02–08 NY) / NY (08–14 NY);
- approach: signed 60-min move INTO the level before the sweep candle, in ATR: < 0.5 / 0.5–1.0 / ≥ 1.0;
- touches: earlier touch episodes of the level today (within 0.1 ATR): 0 / 1 / ≥ 2;
- wick: depth beyond the level in ATR: < 0.15 / 0.15–0.4 / ≥ 0.4;
- reclaim: close back inside in ATR: < 0.15 / ≥ 0.15;
- h4: the rejection side is with / against the H4 EMA20 slope.

Cells = each single condition and each pair of conditions, within one TF. PLACEBO per TF = random candles of that TF in the
same hours with a fake upper level between their close and high (same shape, no level).

"FOUND" = a cell with n ≥ 250 in 2017–23 AND n ≥ 80 in 2024-01 → end, P(target first) ≥ 0.30 AND mean net R > 0 in BOTH
periods. The number of cells looked at is reported. If nothing is found → close the rejection-at-levels topic.
"""
import sys
from itertools import combinations

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.levels import build_levels  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index; N = len(bars)
o, h, l, c, A, end_i, mins, day = D["o"], D["h"], D["l"], D["c"], D["A"], D["end_i"], D["mins"], D["day"]
spr = np.asarray(COST.effective_spread(bars["spread"]))
fixed_cost = 2 * COST.commission_per_unit_side + 2 * COST.slip_market
arr = context_arrays(bars, build_levels(bars, 25.0))
slope = arr["ema20_h4"] - arr["ema20_h4_prev"]
LEVELS = (("PD", "pdh", "pdl"), ("PW", "pwh", "pwl"), ("ASIA", "ash", "asl"))
pos = np.arange(N)


def tf_candles(rule):
    if rule == "1min":
        return pos, pos                       # first and last M1 bar of each candle
    g = pd.Series(pos, index=idx).resample(rule, label="left", closed="left")
    f, la = g.first().dropna().astype(int).to_numpy(), g.last().dropna().astype(int).to_numpy()
    return f, la


def trade(i_last, side, ext):
    """side −1 = sell (rejection of an upper level). Returns (hit, gross R, net R, d_atr) or None."""
    k = i_last + 1; e = end_i[i_last]
    if k >= e or not np.isfinite(A[i_last]):
        return None
    entry = o[k] + (spr[k] if side > 0 else 0.0)
    stop = ext - side * 0.05 * A[i_last]
    d = side * (entry - stop)
    if d <= 0:
        return None
    tgt = entry + side * A[i_last]
    hh, ll, ss = h[k:e + 1], l[k:e + 1], spr[k:e + 1]
    adv = (hh + ss) if side < 0 else ll          # sells are stopped on the ask
    fav = (ll + ss) if side < 0 else hh
    st = np.flatnonzero(side * (adv - stop) <= 0); tp = np.flatnonzero(side * (fav - tgt) >= 0)
    s0 = st[0] if len(st) else 10 ** 9; t0 = tp[0] if len(tp) else 10 ** 9
    if s0 <= t0 and s0 < 10 ** 9:
        pnl = -d; hit = False
    elif t0 < 10 ** 9:
        pnl = A[i_last]; hit = True
    else:
        px = c[e] + (spr[e] if side < 0 else 0.0); pnl = side * (px - entry); hit = False
    cost = fixed_cost + (spr[k] if side < 0 else 0.0)   # the spread is already in a buy's entry
    return hit, pnl / d, (pnl - cost) / d, d / A[i_last]


day_start = pd.Series(pos).groupby(day).transform("first").to_numpy()
rows = []
rng = np.random.default_rng(0)
for tf, rule in (("M1", "1min"), ("M5", "5min"), ("M15", "15min"), ("H1", "1h")):
    f, la = tf_candles(rule)
    ch = np.maximum.reduceat(h, f) if rule != "1min" else h
    cl = np.minimum.reduceat(l, f) if rule != "1min" else l
    cc = c[la]
    ok = (mins[la] >= 480) & (mins[la] < 1200) & np.isfinite(A[la]) & (day[f] == day[la])
    for lvname, up_col, dn_col in LEVELS:
        for col, up in ((up_col, True), (dn_col, False)):
            L = arr[col][f]
            with np.errstate(invalid="ignore"):
                sw = ok & ((ch > L) & (cc < L) if up else (cl < L) & (cc > L))
            ids = np.flatnonzero(sw)
            if not len(ids):
                continue
            first = pd.Series(ids).groupby(day[la[ids]]).first().to_numpy()
            for j in first:
                i0, i1, Lv = f[j], la[j], L[j]
                side = -1 if up else 1
                res = trade(i1, side, ch[j] if up else cl[j])
                if res is None:
                    continue
                a = A[i1]
                ref = c[max(i0 - 61, 0)]
                appr = ((c[i0 - 1] - ref) if up else (ref - c[i0 - 1])) / a
                s0 = day_start[i0]
                near = (h[s0:i0] >= Lv - 0.1 * a) if up else (l[s0:i0] <= Lv + 0.1 * a)
                tch = int((near[1:] & ~near[:-1]).sum() + (near[0] if len(near) else 0))
                rows.append({"tf": tf, "level": lvname, "year": idx[i1].year,
                             "session": "LDN" if mins[i1] < 840 else "NY",
                             "approach": "<0.5" if appr < 0.5 else ("0.5-1" if appr < 1 else ">=1"),
                             "touches": "0" if tch == 0 else ("1" if tch == 1 else ">=2"),
                             "wick": (lambda w: "<0.15" if w < 0.15 else ("0.15-0.4" if w < 0.4 else ">=0.4"))(
                                 ((ch[j] - Lv) if up else (Lv - cl[j])) / a),
                             "reclaim": "<0.15" if (((Lv - cc[j]) if up else (cc[j] - Lv)) / a) < 0.15 else ">=0.15",
                             "h4": "with" if ((slope[i1] < 0) if up else (slope[i1] > 0)) else "against",
                             "hit": res[0], "R": res[1], "Rnet": res[2], "d": res[3]})
    # placebo for this TF
    cand = np.flatnonzero(ok & (ch > cc + 0.05 * A[la]))
    for j in rng.choice(cand, min(15000, len(cand)), replace=False):
        res = trade(la[j], -1, ch[j])
        if res is not None:
            rows.append({"tf": tf, "level": "PLACEBO", "year": idx[la[j]].year, "hit": res[0], "R": res[1],
                         "Rnet": res[2], "d": res[3]})
    print(tf, "done", flush=True)

T = pd.DataFrame(rows)
T = T[T.year >= 2017].copy()
T["period"] = np.where(T.year >= 2024, "2024-26", "2017-23")


def summ(g):
    return pd.Series({"n": len(g), "P_target": g.hit.mean(), "BE": (g.d / (1 + g.d)).mean(), "R": g.R.mean(), "Rnet": g.Rnet.mean()})


md = [__doc__.replace("\n", "  \n")]
base = T.groupby(["tf", T.level.eq("PLACEBO").map({True: "PLACEBO", False: "ALL REAL"}), "period"]).apply(summ).unstack("period")
md += ["\n## Baseline: all real sweeps vs placebo\n", base.round(3).to_markdown()]
DIMS = ["level", "session", "approach", "touches", "wick", "reclaim", "h4"]
R = T[T.level != "PLACEBO"]
cells = []
for tf, g in R.groupby("tf"):
    for k in (1, 2):
        for dims in combinations(DIMS, k):
            for key, gg in g.groupby(list(dims)):
                key = key if isinstance(key, tuple) else (key,)
                a_, b_ = gg[gg.period == "2017-23"], gg[gg.period == "2024-26"]
                if len(a_) == 0 or len(b_) == 0:
                    continue
                cells.append({"tf": tf, "cell": " & ".join(f"{d}={v}" for d, v in zip(dims, key)),
                              "n 17-23": len(a_), "P 17-23": a_.hit.mean(), "Rnet 17-23": a_.Rnet.mean(),
                              "n 24-26": len(b_), "P 24-26": b_.hit.mean(), "Rnet 24-26": b_.Rnet.mean(),
                              "BE 24-26": (b_.d / (1 + b_.d)).mean()})
C = pd.DataFrame(cells)
elig = C[(C["n 17-23"] >= 250) & (C["n 24-26"] >= 80)]
found = elig[(elig["P 17-23"] >= 0.30) & (elig["P 24-26"] >= 0.30) & (elig["Rnet 17-23"] > 0) & (elig["Rnet 24-26"] > 0)]
md += [f"\nCells looked at: {len(C)}; with enough trades: {len(elig)}; FOUND: {len(found)}\n"]
if len(found):
    md += ["\n## FOUND cells\n", found.round(3).to_markdown(index=False)]
top = elig.assign(minR=elig[["Rnet 17-23", "Rnet 24-26"]].min(axis=1)).sort_values("minR", ascending=False).head(15)
md += ["\n## Best 15 eligible cells by the worse of the two periods' net R\n", top.round(3).to_markdown(index=False)]
for tf in ("M1", "M5", "M15", "H1"):
    one = C[(C.tf == tf) & ~C.cell.str.contains("&")]
    md += [f"\n## {tf}: single conditions\n", one.drop(columns="tf").round(3).to_markdown(index=False)]
md.append(f"\n# Verdict: **{'FOUND ' + str(len(found)) + ' cell(s)' if len(found) else 'NOTHING FOUND → close the topic'}**")
(config.REPORTS / "sweep_map.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:4]))
print(top.round(3).to_string(index=False))
