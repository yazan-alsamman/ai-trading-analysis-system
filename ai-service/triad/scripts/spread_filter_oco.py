"""Two uses of tick spread spikes (gold, tick period 2025-01-02 → 2026-11-05).

A. NO-ENTRY FILTER: are trades whose signal comes within K minutes after a spread spike worse than the rest?
   Trade sets: all v1.2 level breaks (no model filter), v1.2 picks (model top 5%), COMPRESS-BO.
   Trades from the research M1 data (Raw account) with the usual cost model; walk-forward scores
   (2025 scored by a model trained < 2025, 2026 by < 2026). The gold lockbox is already spent, so 2026 is usable here.
B. DIRECTION-FREE OCO BREAKOUT after a spike: at the spike minute's close, a buy stop above and a sell stop below the
   last 5 minutes' range (+ 0.05×H1 ATR); the first to fill cancels the other. Stop = the other side of the box
   (FULL) or the box middle (HALF); target 1R / 2R; orders live 15 min; trade max 60 min.
   Run on bid candles built from the ticks, with each minute's AVERAGE tick spread (this account, ≈0.33)
   + $3.5/lot/side commission, and gross (no costs, mid price). Control: the same OCO at random minutes
   (same hours, no spike within 30 min) to see whether the spike adds anything.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS, CostModel
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import build_trades, walk_forward
from tsr.ticks import minute_stats, ny_minutes, spike_times, spread_rel

T0, T1 = pd.Timestamp("2025-01-02", tz="UTC"), pd.Timestamp("2026-11-05 23:59", tz="UTC")
m = minute_stats()
rel = spread_rel(m)
mins_t, _ = ny_minutes(m.index)
spikes = {T: spike_times(m, T, rel=rel) for T in (1.5, 2.0, 3.0)}
spikes = {T: s[(mins_t[m.index.get_indexer(s)] >= 30)] for T, s in spikes.items()}  # not the reopen
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]


def after_spike(ts: pd.DatetimeIndex, sp: pd.DatetimeIndex, K: int) -> np.ndarray:
    """True if a spike minute s satisfies ts − K min < s ≤ ts (s closed by the signal bar's close)."""
    s = sp.tz_localize(None).to_numpy("datetime64[ns]")
    t = ts.tz_localize(None).to_numpy("datetime64[ns]")
    j = np.searchsorted(s, t, side="right") - 1
    ok = j >= 0
    d = np.full(len(t), np.inf)
    d[ok] = (t[ok] - s[j[ok]]) / np.timedelta64(1, "m")
    return d < K


# ---------------- A. filter
bars = load_bars("XAUUSD", allow_lockbox=True)   # gold lockbox already spent (2026 one-shot tests done)
t, X = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
p, _ = walk_forward(t, X, years=range(2019, 2027))
t["p"] = p
ref = np.sort(t.loc[t.period == "OOS 2019-22", "p"].dropna().to_numpy())
t["pct"] = 100 * (1 - np.searchsorted(ref, t.p.to_numpy(), side="right") / len(ref))
t = t[(t.ts >= T0) & (t.ts <= T1)]
sets = {"all breaks": t, "v1.2 picks (top 5%)": t[t.pct <= 5]}

# COMPRESS (same code as scripts/layer_overlap.py)
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx, c = bars.index, bars.close.to_numpy()
hours = (mins >= 30) & (mins < 22 * 60)
g = bars.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
P = D.shift(1)
gw = bars.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
PW = W.shift(1)
ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()


def brk(hi, lo, active, grp):
    up, dn = active & (c > hi), active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = grp[ev.i.to_numpy()]
    return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]


ev = pd.concat([brk(ph, pl, hours & (P.nr7.reindex(day).to_numpy() == True), day),  # noqa: E712
                brk(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                    hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
                brk(ph, pl, hours & (P.volc.reindex(day).to_numpy() == True), day)]).sort_values("i")  # noqa: E712
ev["d"] = day[ev.i.to_numpy()]
ev = ev.drop_duplicates("d")
si, side = ev.i.to_numpy(), ev.s.to_numpy()
k = (si < len(c) - 2) & np.isfinite(atr[si])
o = pd.DataFrame({"ts": idx[si[k]], "side": side[k], "entry_type": "market", "sl_dist": atr[si[k]], "tp_r": 1.5,
                  "force_exit_ts": idx[si[k]] + pd.Timedelta(hours=48)})
ct = simulate(bars, o, cost)
ct = apply_swap(ct[ct.filled], -6.3, 1.6)
sets["COMPRESS"] = ct[(ct.ts >= T0) & (ct.ts <= T1)]

rowsA = []
for name, tt in sets.items():
    ts = pd.DatetimeIndex(tt.ts)
    for T in (1.5, 2.0, 3.0):
        for K in (1, 3, 5, 10, 15, 30):
            f = after_spike(ts, spikes[T], K)
            a, b = tt.r.to_numpy()[f], tt.r.to_numpy()[~f]
            rowsA.append({"trades": name, "spike": f"≥{T}×", "within_min": K, "n_all": len(tt), "n_after_spike": int(f.sum()),
                          "avg_r_after_spike": a.mean() if len(a) else np.nan,
                          "win_after_spike": (a > 0).mean() if len(a) else np.nan,
                          "avg_r_others": b.mean(), "R_saved_by_skipping": -a.sum() if len(a) else 0.0})
A = pd.DataFrame(rowsA)

# ---------------- B. OCO after spikes, on tick candles
tb = m[["open", "high", "low", "close"]].assign(spread=m.s_mean)
tb_mid = pd.DataFrame({"open": m.mid_open, "high": m.mid_high, "low": m.mid_low, "close": m.mid_close, "spread": 0.0})
atr_t = htf_atr(tb, "1h", 24).to_numpy()
NET = CostModel(spread_add=0.0, min_spread=0.0)                    # tick average spread + commission + slippage
GROSS = CostModel(commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0,
                  slip_market=0.0, slip_stop=0.0)
nt = np.sort(cal[cal.importance >= 3].ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"))
bt = m.index.tz_localize(None).to_numpy("datetime64[ns]")
kk = np.searchsorted(nt, bt)
dn = (nt[np.clip(kk, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
dp = (bt - nt[np.clip(kk - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")
near_news = ((dn >= 0) & (dn <= 15)) | ((dp >= 0) & (dp <= 15))
hh5 = m.high.rolling(5).max().to_numpy()
ll5 = m.low.rolling(5).min().to_numpy()
okt = (mins_t >= 30) & (mins_t < 22 * 60) & np.isfinite(atr_t) & (np.arange(len(m)) < len(m) - 80)


def oco(i: np.ndarray, sl_mode: str, tp_r: float, bars_: pd.DataFrame, cost_: CostModel) -> pd.DataFrame:
    buf = 0.05 * atr_t[i]
    up, dn_ = hh5[i] + buf, ll5[i] - buf
    mid = (up + dn_) / 2
    legs = []
    for sd, px in ((1, up), (-1, dn_)):
        sl = np.where(sl_mode == "FULL", dn_ if sd > 0 else up, mid)
        legs.append(pd.DataFrame({"ts": m.index[i], "side": sd, "entry_type": "stop", "entry_price": px, "expiry_bars": 15,
                                  "sl": sl, "tp_r": tp_r, "time_stop_bars": 60, "k": np.arange(len(i))}))
    r = simulate(bars_, pd.concat(legs, ignore_index=True), cost_)
    r = r[r.filled].sort_values(["k", "entry_idx", "r"])      # same-bar double fill → the worse leg (conservative)
    return r.drop_duplicates("k")


spike_mask = np.zeros(len(m), bool)
spike_mask[m.index.get_indexer(spikes[2.0])] = True
recent = pd.Series(spike_mask).rolling(61, center=True, min_periods=1).max().to_numpy() > 0
rng = np.random.default_rng(7)
ctrl_pool = np.flatnonzero(okt & ~near_news & ~recent)
rowsB = []
for T in (1.5, 2.0, 3.0):
    ii = m.index.get_indexer(spikes[T])
    for news_lab, mask in (("no news", ~near_news), ("at news", near_news)):
        i = ii[okt[ii] & mask[ii]]
        if news_lab == "no news" and T == 2.0:
            hrs = mins_t[i] // 60
            ctrl = np.concatenate([rng.choice(ctrl_pool[mins_t[ctrl_pool] // 60 == h], 5, replace=True)
                                   for h in hrs if (mins_t[ctrl_pool] // 60 == h).any()])
            groups = [("spike ≥2× no news", i), ("CONTROL random minutes", np.sort(ctrl))]
        else:
            groups = [(f"spike ≥{T}× {news_lab}", i)]
        for lab, j in groups:
            for sl_mode in ("FULL", "HALF"):
                for tp in (1.0, 2.0):
                    net = oco(j, sl_mode, tp, tb, NET)
                    gro = oco(j, sl_mode, tp, tb_mid, GROSS)
                    rowsB.append({"group": lab, "setups": len(j), "stop": sl_mode, "tp_R": tp, "filled": len(net),
                                  "win_net": (net.r > 0).mean(), "avg_r_net": net.r.mean(), "avg_r_gross": gro.r.mean(),
                                  "cost_r": gro.r.mean() - net.r.mean(), "median_risk_$": net.risk.median()})
B = pd.DataFrame(rowsB)

md = ["# Spread spikes as a no-entry filter and as an OCO breakout trigger (gold)\n", __doc__.replace("\n", "  \n"),
      f"Spikes (not the reopen): " + ", ".join(f"≥{T}×: {len(s)}" for T, s in spikes.items()) + "\n",
      "## A. Trades that start within K minutes after a spike vs the rest\n", A.round(3).to_markdown(index=False),
      "\n## B. OCO breakout after a spike\n", B.round(3).to_markdown(index=False)]
(config.REPORTS / "spread_filter_oco.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
