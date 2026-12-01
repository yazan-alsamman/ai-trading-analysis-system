"""Filters / AI model on the bot replica for the CURRENT regime (user 2026-11-27). Fixed BEFORE running.

Candidates: every M1 bar where the replica's entry rule holds (bot_replica.py: 60-min move ≥ 0.3 H1 ATR, 15-min same way, 5-min
dip), 2024-01 → 2026-11-26, each simulated on its own (E1 + E2 ×2, stop beyond the 45-min extreme, TP 0.4 × stop, 16:55 NY), STANDARD
costs. A BOOK then takes selected candidates one at a time (skips while a setup is open), as the bot does.
PERIODS: SELECT 2024-01 → 2025-06 | VALIDATE 2025-07 → 2025-12 | TEST 2026-01 → 2026-11-26 (one look).
PATH A — RULE FILTERS: on SELECT, per feature quintile of setup R; keep up to 3 filters (each: the better side of one cut at a
  quintile edge, chosen greedily by SELECT book R) while the SELECT book keeps ≥ 5 setups/day.
PATH B — AI: LightGBM regressor on setup R, retrained MONTHLY on all candidates since 2024-01 before that month (walk-forward from
  2025-01). Score threshold = the highest percentile (of 50…95) whose 2025-01 → 2025-06 walk-forward book still has ≥ 5 setups/day.
GATE (TEST 2026): book avg R ≥ +0.05 per setup, t ≥ 2, ≥ 4 setups/day, and above the unfiltered replica book.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from numba import njit

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import CostModel
from tsr.data import load_bars
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.pipeline import PARAMS

STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
b1 = load_bars("XAUUSD", start="2023-06-01", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
idx = bars.index
o, h, l, c = a["open"], a["high"], a["low"], a["close"]
A = a["atr_h1"]
mins = a["mins"]
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
spr = STD.effective_spread(bars["spread"])
ok = (mins >= 30) & (mins < 22 * 60 - 10) & (idx >= pd.Timestamp("2024-01-01", tz="UTC")) & (idx <= pd.Timestamp("2026-11-26 08:00", tz="UTC"))


@njit(cache=True)
def candidates(o, h, l, c, spr, A, end_i, ok, slip):
    n = len(c)
    out = []
    for i in range(61, n - 2):
        if not ok[i] or not np.isfinite(A[i]):
            continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 0
        if m60 >= 0.3 * A[i] and m15 > 0 and m5 < 0:
            s = 1
        elif m60 <= -0.3 * A[i] and m15 < 0 and m5 > 0:
            s = -1
        if s == 0:
            continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        if s > 0:
            stop = l[i - 44:i + 1].min() - 0.05 * A[i]
        else:
            stop = h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i]
        d = s * (e1 - stop)
        d = min(max(d, 0.3 * A[i]), 1.5 * A[i])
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
        out.append((i, s, d, (pnl1 + 2 * pnl2) / risk, j))
    return out


C = pd.DataFrame(candidates(o, h, l, c, spr, A, end_i, ok, STD.slip_market), columns=["i", "s", "d", "R", "j"])
i, s = C.i.to_numpy(), C.s.to_numpy().astype(float)
Ai = A[i]
cal = cal_mod.load_all()
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
nt = np.sort(ev.unique().astype("datetime64[ns]"))
bt = (idx[i] + pd.Timedelta(minutes=1)).tz_localize(None).to_numpy("datetime64[ns]")
jn = np.searchsorted(nt, bt)
LVm = np.column_stack([a[k][i] for k in LEVEL_COLS])
ahead = s[:, None] * (LVm - c[i][:, None])
ahead[~(ahead > 0)] = np.inf
dh, dl = a["day_high"][i], a["day_low"][i]
X = pd.DataFrame({
    "m60": s * (c[i] - c[i - 60]) / Ai, "m15": s * (c[i] - c[i - 15]) / Ai, "m5": s * (c[i] - c[i - 5]) / Ai,
    "m240": s * (c[i] - a["close_lag240"][i]) / Ai, "stop_A": C.d / Ai,
    "trend_h1": s * (c[i] - a["ema50_h1"][i]) / Ai, "slope_h4": s * (a["ema20_h4"][i] - a["ema20_h4_prev"][i]) / Ai,
    "day_move": s * (c[i] - a["day_open"][i]) / a["atr_d1"][i], "to_day_ext": np.where(s > 0, dh - c[i], c[i] - dl) / Ai,
    "pos_day": np.where(s > 0, (c[i] - dl), (dh - c[i])) / np.maximum(dh - dl, 1e-9),
    "vol_regime": a["vol_regime"][i], "h1_vs_d1": Ai / a["atr_d1"][i], "m1_vs_h1": a["atr_m1"][i] / Ai,
    "hour_ny": idx[i].tz_convert("America/New_York").hour, "dow": a["dow"][i],
    "min_to_news": np.clip((nt[np.clip(jn, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m"), 0, 1440),
    "min_since_news": np.clip((bt - nt[np.clip(jn - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m"), 0, 1440),
    "spread_rel": a["spread_rel"][i], "tickvol_rel": a["tickvol_rel"][i], "room_A": np.minimum(ahead.min(1) / Ai, 5)})
C = pd.concat([C, X], axis=1)
C["ts"] = idx[i]
C["day"] = C.ts.dt.tz_convert("America/New_York").dt.date
P_SEL = (C.ts < "2025-07-01").to_numpy()
P_VAL = ((C.ts >= "2025-07-01") & (C.ts < "2026-01-01")).to_numpy()
P_TST = (C.ts >= "2026-01-01").to_numpy()
FE = list(X.columns)
print(f"candidates {len(C):,}", flush=True)


def book(mask):
    sel = C[mask].sort_values("i")
    take, busy = [], -1
    for r in sel.itertuples():
        if r.i <= busy:
            continue
        take.append(r.Index)
        busy = r.j
    return C.loc[take]


def stats(bk, label):
    r = bk.R.to_numpy()
    nd = max(bk.day.nunique(), 1)
    return {"set": label, "setups": len(r), "per day": len(r) / nd, "win %": 100 * np.mean(r > 0), "avg R": r.mean(),
            "t": r.mean() / (r.std() / np.sqrt(len(r))) if len(r) > 2 else np.nan}


rows = []
ALL = np.ones(len(C), bool)
for pn, pm in (("SELECT", P_SEL), ("VALIDATE", P_VAL), ("TEST 2026", P_TST)):
    rows.append({**stats(book(pm), f"replica, no filter — {pn}")})

# PATH A: greedy rule filters on SELECT
filters = []
cur = np.ones(len(C), bool)
for step in range(3):
    best = None
    for f in FE:
        qs = np.nanquantile(C.loc[P_SEL & cur, f], [0.2, 0.4, 0.6, 0.8])
        for q in qs:
            for side in (">", "<"):
                m = cur & ((C[f] > q) if side == ">" else (C[f] < q)).to_numpy()
                bk = book(P_SEL & m)
                st = stats(bk, "")
                if st["per day"] >= 5 and (best is None or st["avg R"] > best[0]):
                    best = (st["avg R"], f, side, q, m)
    if best is None or (filters and best[0] <= stats(book(P_SEL & cur), "")["avg R"] + 0.005):
        break
    filters.append(f"{best[1]} {best[2]} {best[3]:.3g}")
    cur = best[4]
for pn, pm in (("SELECT", P_SEL), ("VALIDATE", P_VAL), ("TEST 2026", P_TST)):
    rows.append(stats(book(pm & cur), f"A filters [{'; '.join(filters)}] — {pn}"))

# PATH B: monthly walk-forward LightGBM
C["p"] = np.nan
months = pd.period_range("2025-01", "2026-11", freq="M")
mon = C.ts.dt.tz_convert(None).dt.to_period("M")
for M in months:
    tr = (mon < M).to_numpy()
    te = (mon == M).to_numpy()
    if te.any():
        mdl = LGBMRegressor(**PARAMS).fit(C.loc[tr, FE], C.R[tr])
        C.loc[te, "p"] = mdl.predict(C.loc[te, FE])
inner = ((C.ts >= "2025-01-01") & (C.ts < "2025-07-01")).to_numpy()
pct_choice = None
for pct in (95, 90, 85, 80, 75, 70, 60, 50):
    thr = np.nanpercentile(C.p[inner], pct)
    st = stats(book(inner & (C.p >= thr).to_numpy()), "")
    if st["per day"] >= 5:
        pct_choice = pct
        break
ref = np.sort(C.p[inner].dropna().to_numpy())
C["pct_rank"] = 100 * np.searchsorted(ref, C.p.fillna(-9).to_numpy(), side="right") / len(ref)
mB = (C.pct_rank >= pct_choice).to_numpy()
for pn, pm in (("SELECT (2025 H1 only, walk-forward)", inner), ("VALIDATE", P_VAL), ("TEST 2026", P_TST)):
    rows.append(stats(book(pm & mB), f"B AI monthly, score ≥ p{pct_choice} — {pn}"))
T = pd.DataFrame(rows)
test = T[T.set.str.endswith("TEST 2026")]
base = test.iloc[0]["avg R"]
ver = [f"- {r.set.split(' — ')[0]}: **{'PASS' if (r['avg R'] >= 0.05 and r.t >= 2 and r['per day'] >= 4 and r['avg R'] > base) else 'FAIL'}**"
       for _, r in test.iloc[1:].iterrows()]
md = [__doc__.replace("\n", "  \n"), f"Candidates: {len(C):,}.\n", T.round(3).to_markdown(index=False), "\n## TEST verdicts\n", "\n".join(ver)]
(config.REPORTS / "bot_filter.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
