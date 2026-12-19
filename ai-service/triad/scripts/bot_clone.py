"""A CLONE of the real bot: a classifier that imitates WHERE it enters (not what is profitable), then 10 years of its trades.
(user 2026-11-27). Fixed before running.

1. Imitation: positives = the bot's 257 real E1 decision minutes (Oct 14 – Nov 26 2026, FxPro M1 pulled from the user's MT5);
   negatives = every other minute in that window while the bot was flat, both sides. Features are side-oriented indicators on
   M1 / M5 / M15 (price vs EMA 9/21/50/200, RSI14, Bollinger %b, stochastic, MACD histogram, EMA9−EMA21) + momentum 1–240 min,
   distance to the 60-min high/low, NY hour. LightGBM classifier. Threshold = the score that gives the bot's 7.6 setups/day
   in the live window with the book rule below. Fidelity = share of the real entries the clone also takes (± 3 min, same side).
2. Book: one setup at a time, ≥ 10 min after the previous setup closed (the bot's own minimum gap); management = the replica's
   (stop beyond the 45-min extreme within 0.3–1.5 H1 ATR, TP 0.4 × stop, E2 limit 15% deeper with 2× lot, out 16:55 NY), STANDARD costs.
3. Results by year 2016 → 2026-11-26 and with the 3-month ON/OFF switch (bot_regime_switch.py).
Caveat: the clone is trained on 6 weeks of one regime; on older years it imitates "what this bot would have done" only roughly.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

from tsr import config
from tsr.costs import CostModel
from tsr.data import load_bars
from tsr.levels import build_levels, day_end_utc, htf_atr

STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
bars = bars[bars.index <= "2026-11-26 08:00"]
idx = bars.index
Aser = htf_atr(bars, "1h", 24)
A = Aser.to_numpy()


def ind(x, tag):
    c = x.close
    out = {}
    for n in (9, 21, 50, 200):
        out[f"{tag}_c_ema{n}"] = c - c.ewm(span=n, adjust=False).mean()
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    out[f"{tag}_rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan)) - 50
    m, sd = c.rolling(20).mean(), c.rolling(20).std()
    out[f"{tag}_pctb"] = (c - m) / (2 * sd)
    ll, hh = x.low.rolling(14).min(), x.high.rolling(14).max()
    out[f"{tag}_stoch"] = 100 * (c - ll) / (hh - ll) - 50
    e12, e26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    mac = e12 - e26
    out[f"{tag}_macdh"] = mac - mac.ewm(span=9, adjust=False).mean()
    out[f"{tag}_ema9_21"] = c.ewm(span=9, adjust=False).mean() - c.ewm(span=21, adjust=False).mean()
    return pd.DataFrame(out, index=x.index)


parts = [ind(bars, "m1")]
for tf in (5, 15):
    r = bars.resample(f"{tf}min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    f = ind(r, f"m{tf}")
    f.index = f.index + pd.Timedelta(minutes=tf - 1)
    parts.append(f.reindex(idx, method="ffill"))
F = pd.concat(parts, axis=1)
price_cols = [c_ for c_ in F.columns if any(k in c_ for k in ("c_ema", "macdh", "ema9_21"))]
F[price_cols] = F[price_cols].div(Aser, axis=0)
c = bars.close
for n in (1, 5, 15, 60, 240):
    F[f"mom{n}"] = (c - c.shift(n)) / Aser
F["hi60"] = (bars.high.rolling(60).max() - c) / Aser
F["lo60"] = (c - bars.low.rolling(60).min()) / Aser
DIRS = [c_ for c_ in F.columns if c_ not in ("hi60", "lo60")]
hour = idx.tz_convert("America/New_York").hour.to_numpy()


def oriented(Fm, s):
    X = Fm[DIRS] * s
    X["to_ext_ahead"] = Fm.hi60 if s > 0 else Fm.lo60
    X["from_ext_behind"] = Fm.lo60 if s > 0 else Fm.hi60
    X["hour_ny"] = hour[Fm.index_pos] if hasattr(Fm, "index_pos") else hour[: len(Fm)]
    return X


F["pos"] = np.arange(len(F))
# ---------------------------------------------------------------- 1. imitation in the live window
P = pd.read_parquet(config.DATA / "raw" / "bots" / "bot1_positions.parquet")
bot, E1 = P[P.entry_kind.notna()], P[P.entry_kind == "E1"]
win = (idx >= "2026-10-14 15:00") & (idx <= "2026-11-26 08:00")
busy = np.zeros(len(idx), bool)
for _, g in bot.groupby("sl_init"):
    busy[idx.searchsorted(g.t_open.min()): idx.searchsorted(g.t_close.max()) + 1] = True
ei = idx.searchsorted(E1.t_open.dt.floor("min")) - 1
lab = {1: np.zeros(len(idx), int), -1: np.zeros(len(idx), int)}
for i_, s_ in zip(ei, E1.s):
    lab[int(s_)][i_] = 1


def side_frame(mask, s):
    Fm = F[mask]
    X = Fm[DIRS] * s
    X["to_ext_ahead"] = (Fm.hi60 if s > 0 else Fm.lo60).to_numpy()
    X["from_ext_behind"] = (Fm.lo60 if s > 0 else Fm.hi60).to_numpy()
    X["hour_ny"] = hour[Fm.pos.to_numpy()]
    return X


pool = win & (~busy | (lab[1] == 1) | (lab[-1] == 1))
Xtr = pd.concat([side_frame(pool, 1), side_frame(pool, -1)])
ytr = np.r_[lab[1][pool], lab[-1][pool]]
okr = Xtr.notna().all(1).to_numpy()
clf = LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20, subsample=0.8, subsample_freq=1,
                     colsample_bytree=0.7, reg_lambda=5.0, class_weight="balanced", verbose=-1).fit(Xtr[okr], ytr[okr])
# score every minute 2016 → 2026, both sides
ok_all = F.notna().all(1).to_numpy()
lv = build_levels(bars, 25.0)
mins = lv["mins"].to_numpy()
elig = ok_all & (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
pb = np.full(len(idx), -1.0); ps = np.full(len(idx), -1.0)
pb[elig] = clf.predict_proba(side_frame(elig, 1))[:, 1]
ps[elig] = clf.predict_proba(side_frame(elig, -1))[:, 1]
score = np.maximum(pb, ps)
side = np.where(pb >= ps, 1, -1)
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
spr = STD.effective_spread(bars["spread"])
o, h, l, cc = bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()


@njit(cache=True)
def book(score, side, thr, o, h, l, c, spr, A, end_i, slip, gap, lo_i, hi_i):
    out = []
    i = lo_i
    ready = lo_i
    n = len(c)
    while i < hi_i:
        if i < ready or score[i] < thr or not np.isfinite(A[i]) or i < 61:
            i += 1; continue
        s = side[i]
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        stop = (l[i - 44:i + 1].min() - 0.05 * A[i]) if s > 0 else (h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i])
        d = min(max(s * (e1 - stop), 0.3 * A[i]), 1.5 * A[i])
        stop = e1 - s * d
        tp = e1 + s * 0.4 * d
        e2p = e1 - s * 0.15 * d
        e2 = 0.0; f2 = False; pnl1 = 0.0; pnl2 = 0.0; done = False
        last = end_i[k]
        j = k
        while j <= last:
            if not f2 and j > k:
                if (s > 0 and l[j] + spr[j] <= e2p) or (s < 0 and h[j] >= e2p):
                    f2 = True
                    e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
            adv = l[j] if s > 0 else h[j] + spr[j]
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (adv - stop) <= 0:
                px = stop - s * slip
                pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0; done = True; break
            if j > k and s * (fav - tp) >= 0:
                pnl1 = s * (tp - e1); pnl2 = s * (tp - e2) if f2 else 0.0; done = True; break
            j += 1
        if not done:
            j = min(last + 1, n - 1)
            px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip
            pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0
        risk = d + (2 * s * (e2 - stop) if f2 else 0.0)
        out.append((i, s, (pnl1 + 2 * pnl2) / risk, j))
        ready = j + gap
        i = j + 1
    return out


lo_w, hi_w = int(np.flatnonzero(win)[0]), int(np.flatnonzero(win)[-1])
days_w = len(np.unique(idx[win].tz_convert("America/New_York").date))
thr_lo, thr_hi = 0.0, 1.0
for _ in range(25):
    mid = (thr_lo + thr_hi) / 2
    n_ = len(book(score, side, mid, o, h, l, cc, spr, A, end_i, STD.slip_market, 10, lo_w, hi_w))
    thr_lo, thr_hi = (mid, thr_hi) if n_ / days_w > 7.6 else (thr_lo, mid)
THR = (thr_lo + thr_hi) / 2
W = pd.DataFrame(book(score, side, THR, o, h, l, cc, spr, A, end_i, STD.slip_market, 10, lo_w, hi_w), columns=["i", "s", "R", "j"])
real = set()
for i_, s_ in zip(ei, E1.s):
    for d_ in range(-3, 4):
        real.add((i_ + d_, int(s_)))
fid = np.mean([(r.i, r.s) in real for r in W.itertuples()])
rec = np.mean([any(((i_ + d_), int(s_)) in set(zip(W.i, W.s)) for d_ in range(-3, 4)) for i_, s_ in zip(ei, E1.s)])
md = [__doc__.replace("\n", "  \n"), f"Live window: clone {len(W) / days_w:.1f} setups/day (bot 7.6), avg {W.R.mean():+.3f}R, win {np.mean(W.R > 0):.0%} "
      f"(bot +0.035R, 70%). Clone entries that match a real entry (±3 min, same side): {fid:.0%}; real entries the clone also takes: {rec:.0%}.\n"]
# ---------------------------------------------------------------- 2–3. ten years
lo_all = int(np.searchsorted(idx, pd.Timestamp("2016-01-04", tz="UTC")))
H = pd.DataFrame(book(score, side, THR, o, h, l, cc, spr, A, end_i, STD.slip_market, 10, lo_all, len(idx) - 2), columns=["i", "s", "R", "j"])
H["ts"] = idx[H.i.to_numpy()]
H["month"] = H.ts.dt.tz_convert(None).dt.to_period("M")
M = H.groupby("month").R.agg(["size", "sum"])
M = M.reindex(pd.period_range(M.index.min(), M.index.max(), freq="M"), fill_value=0)
on = ((M["sum"].rolling(3).sum().shift(1) / M["size"].rolling(3).sum().shift(1)) > 0)
H["on"] = H.month.map(on).fillna(False)
Y = H.groupby(H.ts.dt.year).agg(setups=("R", "size"), per_day=("R", lambda x: len(x) / 258), avg_R=("R", "mean"), total_R=("R", "sum"),
                                 switched_total_R=("R", lambda x: x[H.loc[x.index, "on"]].sum()))
sw = H[H.on]
eq = np.cumsum(sw.R.to_numpy())
md += ["## Clone, 2016 → 2026 (net R per setup, STANDARD costs)\n", Y.round(3).to_markdown(),
       f"\nAlways on: {len(H)} setups, {H.R.mean():+.3f}R, total {H.R.sum():+.0f}R. With the 3-month switch: on {int(on.sum())}/{len(on)} months, "
       f"{len(sw)} setups, {sw.R.mean():+.3f}R (t {sw.R.mean() / (sw.R.std() / np.sqrt(len(sw))):.2f}), total {sw.R.sum():+.0f}R, "
       f"max DD {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():.0f}R."]
(config.REPORTS / "bot_clone.md").write_text("\n".join(md), encoding="utf-8")
H.to_parquet(config.DATA / "raw" / "bots" / "clone_trades.parquet")
print("\n".join(md[1:]))
