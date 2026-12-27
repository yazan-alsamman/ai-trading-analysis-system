"""PWREJ (Previous Week REJection) from the user's GoldLive EA, replicated exactly as described (2026-11-27). Fixed before running.

LEVELS each week (previous trading week high H, low L, close C, range R = H − L): H+2R, H+R, H, C, L, L−R, L−2R.
SIGNAL on a closed M5 bar opening 02:00–12:50 NY, Mon–Fri: the bar trades through a level coming from the previous M5 close's side
  and closes within 0.05 × ATR(14, M5) of it (the level nearest the close). From below → SELL, from above → BUY.
ENTRY: market at the next M5 bar's open. TARGET: the next level on the side price came from. STOP: the midpoint between the level
  and the next level beyond it (no level beyond → no trade). COST FILTER: target ≥ 3 × cost and stop ≥ 1.5 × cost, cost = spread + $0.07.
5-HOUR RULE: 5 h after entry, if the trade is ≥ +1R the stop moves to +1R and it runs; otherwise it is closed. Everything closes at
  13:00 NY. One trade at a time. Costs: FxPro Raw (spread + $0.05 buffer, $0.07 commission round trip, stop slippage).
CHECKS: by year; 2016–2023 vs 2024–2026; without the 5-h rule; without the cost filter; base levels (H, C, L) vs extended levels;
  correlation with v1.2 and BOTX; the claim from the EA file (FxPro 2026: +0.475R on 82 trades).
"""
import numpy as np
import pandas as pd
from numba import njit

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels

RAW = INSTRUMENTS["XAUUSD"]["cost"]
b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
bars = bars[bars.index <= "2026-11-26 08:00"]
lv = build_levels(bars, 25.0)
idx = bars.index
o1, h1, l1, c1 = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
spr1 = RAW.effective_spread(bars["spread"])
week = lv["week"].to_numpy()
W = bars.groupby(week).agg(H=("high", "max"), L=("low", "min"), C=("close", "last")).shift(1)
R = W.H - W.L
LV = np.column_stack([(W.L - 2 * R), (W.L - R), W.L, W.C, W.H, (W.H + R), (W.H + 2 * R)])   # sorted low → high
KIND = np.array([2, 1, 0, 0, 0, 1, 2])            # 0 = base (L, C, H), 1 = ±1 range, 2 = ±2 ranges
lv_week = pd.DataFrame(LV, index=W.index)
# M5 bars
m5 = bars.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift()
tr = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
atr5 = tr.rolling(14).mean().shift(1).to_numpy()
ny5 = m5.index.tz_convert("America/New_York")
tod5 = ny5.hour * 60 + ny5.minute
dow5 = ny5.dayofweek
wk5 = build_levels(m5, 25.0)["week"].to_numpy()
L5 = lv_week.reindex(wk5).to_numpy()
# M1 index of each M5 bar's open, and of 13:00 NY that day
m1_of = idx.searchsorted(m5.index)
day13 = (ny5.normalize() + pd.Timedelta(hours=13)).tz_convert("UTC")
m1_13 = idx.searchsorted(day13)

sig = []
mc, mh, ml = m5.close.to_numpy(), m5.high.to_numpy(), m5.low.to_numpy()
for k in range(1, len(m5) - 1):
    if not (120 <= tod5[k] <= 770) or dow5[k] > 4 or not np.isfinite(atr5[k]) or not np.isfinite(L5[k]).all():
        continue
    lv7 = L5[k]
    best = None
    for q in range(7):
        Lq = lv7[q]
        if pc.iat[k] < Lq <= mh[k] and abs(mc[k] - Lq) <= 0.05 * atr5[k]:
            cand = (abs(mc[k] - Lq), q, -1)                       # came from below → SELL
        elif pc.iat[k] > Lq >= ml[k] and abs(mc[k] - Lq) <= 0.05 * atr5[k]:
            cand = (abs(mc[k] - Lq), q, 1)                        # came from above → BUY
        else:
            continue
        if best is None or cand[0] < best[0]:
            best = cand
    if best is None:
        continue
    _, q, s = best
    if s < 0:
        if q == 6 or q == 0:
            continue
        tgt, beyond = lv7[q - 1], lv7[q + 1]
    else:
        if q == 0 or q == 6:
            continue
        tgt, beyond = lv7[q + 1], lv7[q - 1]
    sig.append((k, s, q, lv7[q], tgt, (lv7[q] + beyond) / 2))
S = pd.DataFrame(sig, columns=["k", "s", "q", "level", "tgt", "stop"])
S["e_i"] = m1_of[S.k.to_numpy() + 1]
S["end_i"] = m1_13[S.k.to_numpy()]
S = S[S.e_i < S.end_i].reset_index(drop=True)
S["kind"] = KIND[S.q.to_numpy()]


@njit(cache=True)
def run(e_i, end_i, s_, tgt, stop, o, h, l, c, spr, comm, slip, cost_filter, five_h):
    n = len(e_i)
    out = np.full(n, np.nan)
    ex = np.full(n, -1)
    busy = -1
    for k in range(n):
        i0 = e_i[k]
        if i0 <= busy:
            continue
        s = s_[k]
        e = o[i0] + (spr[i0] if s > 0 else 0.0)
        risk = s * (e - stop[k])
        rew = s * (tgt[k] - e)
        cost = spr[i0] + comm
        if risk <= 0 or rew <= 0:
            continue
        if cost_filter and (rew < 3 * cost or risk < 1.5 * cost):
            continue
        sl = stop[k]
        tp = tgt[k]
        pnl = np.nan
        j = i0
        t5 = i0 + 300
        while j < end_i[k]:
            if five_h and j == t5:
                px = c[j - 1] - (0.0 if s > 0 else -spr[j - 1])
                if s * (px - e) >= risk:
                    sl = e + s * risk
                else:
                    pnl = s * ((o[j] + (spr[j] if s < 0 else 0.0)) - e); break
            adv = l[j] if s > 0 else h[j] + spr[j]
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (adv - sl) <= 0:
                pnl = s * (sl - s * slip - e); break
            if j > i0 and s * (fav - tp) >= 0:
                pnl = s * (tp - e); break
            j += 1
        if pnl != pnl:
            pnl = s * ((o[j] + (spr[j] if s < 0 else 0.0)) - e)
        out[k] = (pnl - comm) / risk
        ex[k] = j
        busy = j
    return out, ex


def go(cost_filter=True, five_h=True, kinds=(0, 1, 2)):
    m = S.kind.isin(kinds).to_numpy()
    T = S[m].reset_index(drop=True)
    r, ex = run(T.e_i.to_numpy().astype(np.int64), T.end_i.to_numpy().astype(np.int64), T.s.to_numpy().astype(np.int64),
                T.tgt.to_numpy(), T.stop.to_numpy(), o1, h1, l1, c1, spr1, 2 * RAW.commission_per_unit_side, RAW.slip_stop,
                cost_filter, five_h)
    T["r"], T["ex"] = r, ex
    T = T.dropna(subset=["r"])
    T["ts"] = idx[T.e_i.to_numpy()]
    return T


def summ(T, label):
    out = []
    for name, m in (("2016–2023", T.ts.dt.year <= 2023), ("2024–2025", T.ts.dt.year.between(2024, 2025)), ("2026", T.ts.dt.year == 2026),
                    ("ALL", T.ts.dt.year > 0)):
        r = T.r[m]
        out.append({"variant": label, "period": name, "trades": len(r), "per week": len(r) / max(T.ts[m].dt.to_period("W").nunique(), 1),
                    "win %": 100 * (r > 0).mean(), "avg R": r.mean(), "total R": r.sum(),
                    "t": r.mean() / (r.std() / np.sqrt(len(r))) if len(r) > 2 else np.nan})
    return out


main = go()
rows = summ(main, "PWREJ as described")
rows += summ(go(five_h=False), "without the 5-h rule")
rows += summ(go(cost_filter=False), "without the cost filter")
rows += summ(go(kinds=(0,)), "base levels only (H, C, L)")
rows += summ(go(kinds=(1, 2)), "extended levels only (±1, ±2 ranges)")
T = pd.DataFrame(rows)
Y = main.groupby(main.ts.dt.year).r.agg(["size", "mean", "sum"]).rename(columns={"size": "trades", "mean": "avg R", "sum": "total R"})
main.to_parquet(config.DATA / "raw" / "bots" / "pwrej_trades.parquet")
md = [__doc__.replace("\n", "  \n"), "## Results (net R, FxPro Raw costs)\n", T.round(3).to_markdown(index=False), "\n## By year (as described)\n",
      Y.round(3).to_markdown()]
(config.REPORTS / "pwrej.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
