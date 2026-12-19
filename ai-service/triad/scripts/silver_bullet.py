"""ICT Silver Bullet, exact-as-possible rules (user 2026-11-27). Fixed BEFORE running.

WINDOWS (New York): 03:00–04:00, 10:00–11:00, 14:00–15:00. The whole setup must form inside the window; at most one trade per
window (the first valid setup).
SETUP on timeframe TF (M1 or M5), swings = fractals (2 bars each side, known 2 bars after the pivot):
  1. SWEEP: a bar trades below the latest known swing low (sell-side liquidity) — for a long; mirror for a short.
  2. MSS: after the sweep, a bar CLOSES above the latest swing high known at the sweep (market structure shift).
  3. FVG: the last bullish fair value gap in the leg from the sweep to the MSS bar (low[k] > high[k−2]).
  4. ENTRY: limit at the FVG midpoint (CE), live until the window ends.
  5. STOP (user's rule): below the LOWEST LOW of the whole leg that broke structure (sweep → MSS), minus 0.1 × ATR(14, TF).
  6. TARGET: opposite liquidity = the nearest of {previous day high, Asia (20:00–00:00) high, London (02:00–05:00) high,
     highest high of the 4 h before the MSS} that pays ≥ 1R; if none, 2R.
  7. Out at the day's end (gold 16:55 NY, Nasdaq 15:59 NY). Costs: gold FxPro Raw, Nasdaq spread × 1.5.
VARIANTS (4 per market): TF M1 / M5 × BIAS none / premium-discount (longs only below the previous day's 50% level, shorts only
  above — ICT's dealing-range rule).
PLACEBO: at each real fill, a random-side market trade with the same stop distance and the same R target.
SELECTION and GATES (written now):
  GOLD: choose the variant with the best avg net R on 2019–22 (≥ 60 trades); check on 2023–25: PASS = avg ≥ +0.05R, t ≥ 2,
        ≥ 100 trades, ≥ 0.05R above its placebo. A PASS gets one 2026 look.
  NASDAQ: choose on the design years 2016–21; check on 2022–25 with the same gate; a PASS then goes to S&P 500 (untouched).
usage: python scripts/silver_bullet.py gold|nq
"""
import sys

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod  # noqa: F401
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

MKT = sys.argv[1] if len(sys.argv) > 1 else "gold"
if MKT == "gold":
    bars, COST, END_T = load_bars("XAUUSD"), INSTRUMENTS["XAUUSD"]["cost"], (16, 55)
    PER = {"choose": (2019, 2022), "check": (2023, 2025)}
else:
    bars, COST, END_T = load_bars("NAS100"), INSTRUMENTS["NAS100"]["cost"], (15, 59)
    PER = {"choose": (2016, 2021), "check": (2022, 2025)}
bars = bars[bars.index < pd.Timestamp("2026-01-01", tz="UTC")]
idx1 = bars.index
ny1 = idx1.tz_convert("America/New_York")
tod1 = np.asarray(ny1.hour * 60 + ny1.minute)
day1 = np.asarray((ny1 + pd.Timedelta(hours=6)).tz_localize(None).normalize())

# session liquidity per trading day (known before the windows that use it)
F = pd.DataFrame({"day": day1, "tod": tod1, "h": bars.high.to_numpy(), "l": bars.low.to_numpy(), "c": bars.close.to_numpy()})
g = F.groupby("day")
Dd = pd.DataFrame({"h": g.h.max(), "l": g.l.min()})
Dd["pdh"], Dd["pdl"] = Dd.h.shift(1), Dd.l.shift(1)
asia = F[(F.tod >= 1200) | (F.tod < 0)].groupby("day")          # 20:00–24:00 of the session's first evening
Dd["ash"], Dd["asl"] = asia.h.max(), asia.l.min()
ldn = F[(F.tod >= 120) & (F.tod < 300)].groupby("day")
Dd["lnh"], Dd["lnl"] = ldn.h.max(), ldn.l.min()
WINDOWS = [(180, 240), (600, 660), (840, 900)]
rng = np.random.default_rng(0)


def tf_bars(tf):
    if tf == 1:
        b = bars[["open", "high", "low", "close"]].copy()
    else:
        b = bars.resample(f"{tf}min", label="left", closed="left").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    ny = b.index.tz_convert("America/New_York")
    b["tod"] = np.asarray(ny.hour * 60 + ny.minute)
    b["day"] = np.asarray((ny + pd.Timedelta(hours=6)).tz_localize(None).normalize())
    hl = b.high - b.low
    pc = b.close.shift()
    tr = np.maximum(hl, np.maximum((b.high - pc).abs(), (b.low - pc).abs()))
    b["atr"] = tr.rolling(14).mean().shift(1)
    h, l = b.high.to_numpy(), b.low.to_numpy()
    n = len(b)
    sh = np.zeros(n, bool); sl = np.zeros(n, bool)
    sh[2:-2] = (h[2:-2] > np.maximum(h[1:-3], h[:-4])) & (h[2:-2] >= np.maximum(h[3:-1], h[4:]))
    sl[2:-2] = (l[2:-2] < np.minimum(l[1:-3], l[:-4])) & (l[2:-2] <= np.minimum(l[3:-1], l[4:]))
    # latest swing high/low KNOWN at bar i (pivot k is known after bar k+2 closes → usable from bar k+3)
    last_sh = pd.Series(np.where(sh, h, np.nan)).shift(3).ffill().to_numpy()
    last_sl = pd.Series(np.where(sl, l, np.nan)).shift(3).ffill().to_numpy()
    b["lsh"], b["lsl"] = last_sh, last_sl
    b["hh240"] = b.high.rolling(max(240 // tf, 2)).max().shift(1)
    b["ll240"] = b.low.rolling(max(240 // tf, 2)).min().shift(1)
    return b, tf


def setups(b, tf, bias):
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    tod, day, atr = b.tod.to_numpy(), b.day.to_numpy(), b.atr.to_numpy()
    lsh, lsl = b.lsh.to_numpy(), b.lsl.to_numpy()
    out = []
    start_of = pd.Series(np.arange(len(b))).groupby([day, tod // 60]).first()
    for (d, hr), i0 in start_of.items():
        win = [w for w in WINDOWS if w[0] == hr * 60]
        if not win or d not in Dd.index:
            continue
        ws, we = win[0]
        i1 = i0
        while i1 < len(b) and day[i1] == d and tod[i1] + tf <= we:
            i1 += 1
        if i1 - i0 < 4 or not np.isfinite(atr[i0]):
            continue
        done = False
        sweep_long = sweep_short = None
        for i in range(i0, i1):
            if done:
                break
            # sweeps
            if sweep_long is None and np.isfinite(lsl[i]) and l[i] < lsl[i] and np.isfinite(lsh[i]):
                sweep_long = (i, lsh[i])
            if sweep_short is None and np.isfinite(lsh[i]) and h[i] > lsh[i] and np.isfinite(lsl[i]):
                sweep_short = (i, lsl[i])
            for side, sw in ((1, sweep_long), (-1, sweep_short)):
                if sw is None or done:
                    continue
                si, ref = sw
                if i <= si:
                    continue
                if (side > 0 and c[i] > ref) or (side < 0 and c[i] < ref):          # MSS
                    fv = None
                    for k in range(i, si + 1, -1):
                        if k - 2 < si - 2:
                            break
                        if side > 0 and l[k] > h[k - 2]:
                            fv = (h[k - 2], l[k]); break
                        if side < 0 and h[k] < l[k - 2]:
                            fv = (h[k], l[k - 2]); break
                    if fv is None:
                        if side > 0: sweep_long = None
                        else: sweep_short = None
                        continue
                    ce = (fv[0] + fv[1]) / 2
                    leg_lo, leg_hi = l[si:i + 1].min(), h[si:i + 1].max()
                    stop = leg_lo - 0.1 * atr[i] if side > 0 else leg_hi + 0.1 * atr[i]
                    risk = (ce - stop) * side
                    if risk <= 0:
                        continue
                    mid = (Dd.at[d, "pdh"] + Dd.at[d, "pdl"]) / 2
                    if bias and np.isfinite(mid) and ((side > 0 and c[i] > mid) or (side < 0 and c[i] < mid)):
                        if side > 0: sweep_long = None
                        else: sweep_short = None
                        continue
                    cands = [Dd.at[d, "pdh"], b.hh240.iat[i]] if side > 0 else [Dd.at[d, "pdl"], b.ll240.iat[i]]
                    cands += ([Dd.at[d, "ash"]] if side > 0 else [Dd.at[d, "asl"]])
                    if ws >= 300:
                        cands += ([Dd.at[d, "lnh"]] if side > 0 else [Dd.at[d, "lnl"]])
                    rr = sorted(((x - ce) * side / risk for x in cands if np.isfinite(x) and (x - ce) * side / risk >= 1.0))
                    tp_r = rr[0] if rr else 2.0
                    close_ts = b.index[i] + pd.Timedelta(minutes=tf)                 # MSS bar close
                    out.append({"ts": close_ts, "side": side, "entry": ce, "sl": stop, "tp": ce + side * tp_r * risk, "tp_r": tp_r,
                                "risk": risk, "win_end_min": we, "day": d})
                    done = True
    return pd.DataFrame(out)


def run(S):
    if S.empty:
        return S
    ny = S.ts.dt.tz_convert("America/New_York")
    mins_left = (S.win_end_min - (ny.dt.hour * 60 + ny.dt.minute)).clip(lower=1)
    end = (pd.to_datetime(S.day) + pd.Timedelta(hours=END_T[0], minutes=END_T[1])).dt.tz_localize("America/New_York").dt.tz_convert("UTC")
    o = pd.DataFrame({"ts": S.ts - pd.Timedelta(minutes=1), "side": S.side, "entry_type": "limit", "entry_price": S.entry,
                      "expiry_bars": mins_left.astype(int), "sl": S.sl, "tp": S.tp, "force_exit_ts": end})
    t = simulate(bars, o, COST)
    S = S.assign(filled=t.filled.to_numpy(), r=np.where(t.filled, t.r, np.nan), entry_time=t.entry_time.to_numpy())
    f = S[S.filled].copy()
    po = pd.DataFrame({"ts": pd.to_datetime(f.entry_time) - pd.Timedelta(minutes=1), "side": rng.choice([-1, 1], len(f)),
                       "entry_type": "market", "sl_dist": f.risk.to_numpy(), "tp_r": f.tp_r.to_numpy(),
                       "force_exit_ts": end[S.filled.to_numpy()].to_numpy()})
    pt = simulate(bars, po, COST)
    f["r_placebo"] = np.where(pt.filled, pt.r, np.nan)
    return f


def stats(f, a, b_):
    m = f[pd.to_datetime(f.day).dt.year.between(a, b_)]
    r = m.r.to_numpy()
    return {"trades": len(r), "per week": len(r) / ((b_ - a + 1) * 52), "win": np.mean(r > 0) if len(r) else np.nan,
            "avg R": r.mean() if len(r) else np.nan, "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 2 else np.nan,
            "placebo R": m.r_placebo.mean(), "median TP R": m.tp_r.median(), "median stop $": m.risk.median()}


rows, keep = [], {}
for tf in (1, 5):
    b, _ = tf_bars(tf)
    for bias in (False, True):
        name = f"M{tf} {'premium/discount' if bias else 'no bias'}"
        f = run(setups(b, tf, bias))
        keep[name] = f
        for pn, (a, b_) in PER.items():
            rows.append({"variant": name, "period": f"{pn} {a}-{b_}", **stats(f, a, b_)})
        print(rows[-2], rows[-1], flush=True)
R = pd.DataFrame(rows)
ch = R[R.period.str.startswith("choose") & (R.trades >= 60)]
best = ch.sort_values("avg R", ascending=False).iloc[0].variant if len(ch) else None
md = [__doc__.replace("\n", "  \n"), f"## {MKT.upper()} results (net R per trade)\n", R.round(3).to_markdown(index=False)]
if best:
    q = R[(R.variant == best) & R.period.str.startswith("check")].iloc[0]
    ok = q["avg R"] >= 0.05 and q.t >= 2 and q.trades >= 100 and q["avg R"] - q["placebo R"] >= 0.05
    f = keep[best]
    by_w = f.groupby(pd.to_datetime(f.ts).dt.tz_convert("America/New_York").dt.hour).r.agg(["size", "mean"])
    md += [f"\nChosen on the choose-years: **{best}** → check-years verdict **{'PASS' if ok else 'FAIL'}**",
           "\n### Chosen variant by window (all years, NY hour of the MSS)\n", by_w.round(3).to_markdown()]
(config.REPORTS / f"silver_bullet_{MKT}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
