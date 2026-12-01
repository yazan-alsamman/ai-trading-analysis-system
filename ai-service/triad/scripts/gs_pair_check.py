"""GOLD vs SILVER pair, quick model-free check (reports/gs_pair_check.md). Design and GO rule FIXED before running (2026-11-28).

Idea: trade the gap between gold and silver, not gold's direction. After one metal out-runs the other over k days, take the
dollar-neutral pair and hold h days. Main hypothesis = REVERSION (buy the laggard, sell the leader). The mirror (MOMENTUM:
buy the leader) is the alternative, checked with the same rule.

Data:
- gold `factory_common.load()`; silver `load_bars("XAGUSD", allow_lockbox=True)`. The silver lockbox was already used
  (USED_silver_v12T.json), so this is not a clean holdout.
- Decision: the close of the 16:49 NY bar on each trading day where both metals have it. Exit: the 16:49 NY close h days later.
- d_k = ln(G_t / G_{t−k}) − ln(S_t / S_{t−k}); z = d_k ÷ the std of d_k over the previous 120 decision days (past only).
- REVERSION: z ≥ +1 → long silver / short gold; z ≤ −1 → long gold / short silver. MOMENTUM = the opposite sides.
- Grid: k ∈ {1, 3, 5} × h ∈ {1, 3, 5}.

Costs, per trade, both legs, as a fraction of notional:
- round trip = effective spread at the decision bar + 2 × commission + 2 × market slip;
- gold: `GOLD_FXPRO_RAW`; silver: `SILVER_FXPRO` (commission placeholder $7/lot/side);
- swap, per night crossed at 17:00 NY (Fri → Mon = 3): long −6.3 %/yr, short +1.6 %/yr of price on each leg. These are
  gold's rates; silver's are assumed the same.

Book:
- each signal is held with weight 1/h, so overlapping trades sum;
- daily P&L = Σ position × (silver log return − gold log return), per leg sign;
- costs are booked on the entry day;
- daily key = the NY date of the 16:49 close where the P&L is realised.

Windows: 2017–2023, 2024-01 → end, 2017 → end.

GO if a direction (REVERSION or MOMENTUM) has, on 2017 → end net of costs:
  (a) at least one cell with net mean daily P&L > 0 in BOTH 2017–23 and 2024 → end, AND a daily t ≥ 2.5 (2017 → end; 2.5 not 2
      because 18 cells are looked at);
  (b) ≥ 5 of its 9 cells net > 0 over 2017 → end (not one lucky cell);
  (c) that best cell's daily correlation with INTRA-5 (`intra5_cd_tp2_R`) ≤ 0.10 over 2024 → end.
Otherwise STOP.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW, SILVER_FXPRO  # noqa: E402
from tsr.data import load_bars  # noqa: E402

P = config.DATA / "processed"
SW_L, SW_S = -6.3, 1.6


def at_1649(bars, cost):
    ny = bars.index.tz_convert("America/New_York")
    m = (ny.hour == 16) & (ny.minute == 49) & (ny.dayofweek < 5)
    b = bars[m]
    eff = cost.effective_spread(b["spread"]).to_numpy() if hasattr(cost.effective_spread(b["spread"]), "to_numpy") \
        else np.asarray(cost.effective_spread(b["spread"]))
    rt = eff + 2 * cost.commission_per_unit_side + 2 * cost.slip_market
    return pd.DataFrame({"px": b.close.to_numpy(), "cost": rt / b.close.to_numpy()}, index=pd.Index(ny[m].date, name="date"))


G = at_1649(load()["bars"], GOLD_FXPRO_RAW)
S = at_1649(load_bars("XAGUSD", allow_lockbox=True), SILVER_FXPRO)
G = G[~G.index.duplicated()]; S = S[~S.index.duplicated()]
X = G.join(S, lsuffix="_g", rsuffix="_s", how="inner").sort_index()
X = X[X.index >= pd.Timestamp("2016-01-01").date()]
lg, ls = np.log(X.px_g.to_numpy()), np.log(X.px_s.to_numpy())
n = len(X)
dates = pd.DatetimeIndex(pd.to_datetime(X.index))
# nights between consecutive decision days (17:00 NY rollover crossed = calendar days between dates)
nights = np.r_[0, (dates[1:] - dates[:-1]).days].astype(float)
ret_s = np.r_[0, np.diff(ls)]; ret_g = np.r_[0, np.diff(lg)]       # return realised on day j (from j-1 close)
spread_ret = ret_s - ret_g                                            # long silver / short gold
cost_pair = X.cost_g.to_numpy() + X.cost_s.to_numpy()
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]


def book(k, h, direction):
    d = np.full(n, np.nan); d[k:] = (lg[k:] - lg[:-k]) - (ls[k:] - ls[:-k])
    sd = pd.Series(d).shift(1).rolling(120, min_periods=100).std().to_numpy()
    z = d / sd
    side = np.zeros(n)                       # +1 = long silver / short gold
    side[z >= 1] = 1; side[z <= -1] = -1     # REVERSION: gold ran ahead (d>0) → buy silver
    if direction == "MOMENTUM":
        side = -side
    pos = np.zeros(n); pnl_cost = np.zeros(n)
    for t in np.flatnonzero(side != 0):
        if t + h >= n:
            continue
        pos[t + 1:t + h + 1] += side[t] / h
        pnl_cost[t] += cost_pair[t] / h
    # swap: long silver/short gold → silver long rate + gold short rate (and mirror); per night, on |weight|
    sw_long_sil = -(SW_L + SW_S) / 100 / 365       # cost per night when long silver / short gold
    sw_long_gld = -(SW_L + SW_S) / 100 / 365       # same rates assumed for both metals → symmetric
    swap = np.where(pos > 0, sw_long_sil, sw_long_gld) * np.abs(pos) * nights
    daily = pos * spread_ret - pnl_cost - swap
    ntr = int((side != 0).sum())
    return pd.Series(daily, index=X.index), pd.Series(pos * spread_ret, index=X.index), ntr


def win(s, lo, hi):
    return s[(s.index >= pd.Timestamp(lo).date()) & (s.index <= pd.Timestamp(hi).date())]


W = (("2017-23", "2017-01-01", "2023-12-31"), ("2024-01 → end", "2024-01-01", "2026-12-31"), ("2017 → end", "2017-01-01", "2026-12-31"))
rows = []
for direction in ("REVERSION", "MOMENTUM"):
    for k in (1, 3, 5):
        for h in (1, 3, 5):
            net, gross, ntr = book(k, h, direction)
            r = {"direction": direction, "k": k, "h": h, "signals": ntr}
            for nm, lo, hi in W:
                s = win(net, lo, hi); g = win(gross, lo, hi)
                r[f"net bp/day {nm}"] = s.mean() * 1e4
                r[f"gross bp/day {nm}"] = g.mean() * 1e4
                r[f"t {nm}"] = s.mean() / (s.std() / np.sqrt(len(s)))
            s = win(net, "2024-01-01", "2026-12-31")
            i5 = I5.reindex(s.index).fillna(0.0)
            r["corr INTRA-5 2024→"] = s.corr(i5)
            r["Sharpe 2017→"] = win(net, "2017-01-01", "2026-12-31").mean() / win(net, "2017-01-01", "2026-12-31").std() * np.sqrt(252)
            rows.append(r)
T = pd.DataFrame(rows)
md = [__doc__.replace("\n", "  \n"), f"\nDecision days with both metals: {n} ({X.index[0]} → {X.index[-1]}). "
      f"Median round-trip pair cost {np.median(cost_pair) * 1e4:.1f} bp (gold {X.cost_g.median() * 1e4:.1f}, silver "
      f"{X.cost_s.median() * 1e4:.1f}).\n"]
verdict = "STOP"
for direction in ("REVERSION", "MOMENTUM"):
    t = T[T.direction == direction].copy()
    md += [f"\n## {direction}\n", t.drop(columns="direction").round(2).to_markdown(index=False)]
    ok_a = t[(t["net bp/day 2017-23"] > 0) & (t["net bp/day 2024-01 → end"] > 0) & (t["t 2017 → end"] >= 2.5)]
    nb = int((t["net bp/day 2017 → end"] > 0).sum())
    if len(ok_a):
        best = ok_a.sort_values("t 2017 → end").iloc[-1]
        c_ok = best["corr INTRA-5 2024→"] <= 0.10
        md.append(f"\n(a) YES (best k={best.k}, h={best.h}, t {best['t 2017 → end']:.2f}) · (b) {nb}/9 positive "
                  f"{'YES' if nb >= 5 else 'NO'} · (c) corr {best['corr INTRA-5 2024→']:+.3f} {'YES' if c_ok else 'NO'}")
        if nb >= 5 and c_ok:
            verdict = f"GO ({direction})"
    else:
        md.append(f"\n(a) NO · (b) {nb}/9 positive")
md.append(f"\n# Verdict: **{verdict}**")
(config.REPORTS / "gs_pair_check.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
