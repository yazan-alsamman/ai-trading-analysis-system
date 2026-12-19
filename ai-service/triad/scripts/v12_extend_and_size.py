"""Two new ways to use the v1.2 model without changing which trades it picks (2026-11-25). Rules fixed before running.

TEST 1 — LET STRONG TRADES LIVE OVERNIGHT
  A v1.2 trade that would be closed at 16:55 NY (day-end exit, not the news exit) and is IN PROFIT at that moment is not
  closed: it is held to 16:55 NY of the next trading day (E-1d) or the one after (E-2d). At 16:55 its stop moves to the
  entry price (breakeven). It is still closed 5 min before any high-impact USD release. Overnight swap is charged
  (long −6.3 %/yr, short +1.6 %/yr of price per calendar night). No extra commission or spread for staying in.
  Eligible: top-2% trades only (…TOP2) or every v1.2 trade (…ALL).  Extended trades do not block new v1.2 signals here
  (reported: how often one is still open when a new v1.2 trade starts).
TEST 2 — SIZE BY THE MODEL'S EXPECTED R
  Expected net R per score = isotonic fit of R on the walk-forward score, fitted on OOS 2019–22 rows only.
  S-KELLY : weight ∝ expected R (clipped 0.25–3), rescaled so the average weight equals v1.2's own (same total risk).
  S-TIERS : top 1% 3R, 1–2% 2R, 2–5% 1R (instead of 2R / 1R).
GATE: total R higher AND return ÷ max DD higher than v1.2 in BOTH OOS 2019–22 and VALID 2023–25 (Raw costs).
Passing variants then get one 2026 test (scripts/v12_extend_and_size.py --final).
"""
import sys

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import day_end_utc, session_info

FINAL = "--final" in sys.argv
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
cal = cal_mod.load_all() if FINAL else cal_mod.load()
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
idx = bars.index
o_, h_, l_ = bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
spr = RAW.effective_spread(bars.spread)
day = session_info(idx)["day"].to_numpy()

t, X = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p, _ = pl.walk_forward(t, X, years=range(2019, 2027) if FINAL else range(2019, 2026))
oos = (t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)
ref = np.sort(p[oos])
t["p_raw"] = p
t["pct"] = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
iso = IsotonicRegression(out_of_bounds="clip").fit(p[oos], t.r.to_numpy()[oos])
t["exp_r"] = iso.predict(np.nan_to_num(p, nan=0.0))
# Kelly normalisation fixed on OOS 2019–22 candidates only (never on the period being judged)
_oc = t[oos & (t.pct <= 5).to_numpy()]
KELLY_NORM = _oc.exp_r.clip(lower=0).mean()
_w12 = np.where(_oc.pct <= 2, 2.0, 1.0).mean()
_wk = (_oc.exp_r.clip(lower=0) / KELLY_NORM).clip(0.25, 3.0).mean()
KELLY_SCALE = _w12 / _wk
# capped version (user decision 2026-11-25): w = clip(expected R / norm × s, 0.25, 2.0), s solved on OOS candidates so the
# average weight equals v1.2's own average weight (same total risk). Fixed here, before any period is judged.
_raw = (_oc.exp_r.clip(lower=0) / KELLY_NORM).to_numpy()
_lo, _hi = 0.1, 20.0
for _ in range(60):
    _mid = (_lo + _hi) / 2
    if np.clip(_raw * _mid, 0.25, 2.0).mean() < _w12:
        _lo = _mid
    else:
        _hi = _mid
CAP2_SCALE = (_lo + _hi) / 2
if FINAL:
    t.loc[t.entry_time >= pd.Timestamp("2026-01-10", tz="UTC"), "period"] = "LOCKBOX 2026"
    t = t[t.period == "LOCKBOX 2026"]
else:
    t = t[np.isfinite(p) & (t.period != "train-only")]
cand = t[t.pct <= 5].copy()
cand["w"] = np.where(cand.pct <= 2, 2.0, 1.0)
book = pl.run_portfolio(cand, bars, RAW, max_pos=3, direction="any")
info = cand.sort_values("p_raw", ascending=False).drop_duplicates(["entry_idx", "side"])
book = book.merge(info[["entry_idx", "side", "w", "pct", "exp_r", "force_exit_ts", "ts"]], on=["entry_idx", "side"])
book["pnl"] = book.w * book.r


def stats(b, col="pnl", wcol="w"):
    out = {}
    for per, g in b.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize())[col].sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = {"trades": len(g), "total_R": g[col].sum(), "max_dd": dd, "ret_dd": g[col].sum() / abs(dd),
                    "R_per_risk": g[col].sum() / g[wcol].sum(), "worst_day": dly.min()}
    return out


def extend(b, days, eligible):
    """Extra R from holding eligible winners past 16:55 NY (breakeven stop, news exits, swap)."""
    b = b.copy()
    b["ext_r"] = 0.0
    b["extended"] = False
    nights_rate = {1: -6.3 / 100 / 365, -1: 1.6 / 100 / 365}
    for k, r in b.iterrows():
        if not eligible(r) or r.reason != "forced" or r.r <= 0:
            continue
        x = int(r.exit_idx)
        sched_end = day_end_utc(pd.DatetimeIndex([pd.Timestamp(day[int(r.entry_idx)])]))[0]
        if abs((idx[x] - sched_end) / pd.Timedelta(minutes=1)) > 2:       # it was the news exit, not 16:55
            continue
        s = int(r.side)
        d_ext = pd.Timestamp(day[int(r.entry_idx)]) + pd.offsets.BDay(days)
        end_t = day_end_utc(pd.DatetimeIndex([d_ext]))[0]
        stop = r.entry_px
        start_px = o_[x] if s > 0 else o_[x] + spr[x]                    # the 16:55 exit price (bid / ask at that open)
        j, exit_px = x, None
        while j + 1 < len(idx):
            j += 1
            bid_o, ask_o = o_[j], o_[j] + spr[j]
            if idx[j] >= end_t:
                exit_px = bid_o if s > 0 else ask_o
                break
            adverse = l_[j] if s > 0 else h_[j] + spr[j]
            if s * (adverse - stop) <= 0:
                px_open = bid_o if s > 0 else ask_o
                exit_px = px_open if s * (px_open - stop) <= 0 else stop
                break
        if exit_px is None:
            continue
        # news exits inside the extension: close at the open of the bar 5 min before a high USD release
        nx = next_news_utc(cal, pd.DatetimeIndex([idx[x] + pd.Timedelta(minutes=1)]))[0]
        if pd.notna(nx) and nx - pd.Timedelta(minutes=5) < idx[j]:
            jn = int(idx.searchsorted(nx - pd.Timedelta(minutes=5)))
            if jn > x:
                ex2 = o_[jn] if s > 0 else o_[jn] + spr[jn]
                lo_seg, hi_seg = l_[x + 1:jn].min() if jn > x + 1 else np.inf, (h_[x + 1:jn] + spr[x + 1:jn]).max() if jn > x + 1 else -np.inf
                if not ((s > 0 and lo_seg <= stop) or (s < 0 and hi_seg >= stop)):
                    exit_px, j = ex2, jn
        nights = ((pd.Timestamp(day[j]) - pd.Timestamp(day[x])) / pd.Timedelta(days=1))
        swap = nights_rate[s] * r.entry_px * nights
        b.at[k, "ext_r"] = (s * (exit_px - start_px) + swap) / r.risk
        b.at[k, "extended"] = True
        b.at[k, "ext_exit_idx"] = j
    b["pnl_ext"] = b.w * (b.r + b.ext_r)
    return b


rows, rows2 = [], []
base = stats(book)
for per, v in base.items():
    rows.append({"variant": "v1.2 (as is)", "period": per, **v})
variants = {}
for days in (1, 2):
    for name, elig in (("TOP2", lambda r: r.w >= 2), ("ALL", lambda r: True)):
        e = extend(book, days, elig)
        variants[f"E-{days}d {name}"] = e
        st = stats(e, "pnl_ext")
        for per, v in st.items():
            g = e[(e.period == per) & e.extended]
            later = book[book.period == per]
            blocked = sum(((later.entry_idx > x.exit_idx) & (later.entry_idx < x.ext_exit_idx)).any() for _, x in g.iterrows())
            rows.append({"variant": f"E-{days}d {name}", "period": per, **v, "extended_trades": len(g),
                         "avg_extra_R": g.ext_r.mean(), "extended_open_when_new_v12": blocked})
# sizing
sz = book.copy()
sz["w_kelly"] = (sz.exp_r.clip(lower=0) / KELLY_NORM).clip(0.25, 3.0) * KELLY_SCALE
sz["w_tiers"] = np.select([sz.pct <= 1, sz.pct <= 2], [3.0, 2.0], 1.0)
sz["w_cap2"] = np.clip(sz.exp_r.clip(lower=0) / KELLY_NORM * CAP2_SCALE, 0.25, 2.0)
for col, name in (("w_kelly", "S-KELLY (∝ expected R, same avg risk)"), ("w_tiers", "S-TIERS (3R / 2R / 1R)"),
                  ("w_cap2", "S-KELLY-CAP2 (∝ expected R, 0.25–2R, same avg risk)")):
    sz["pnl_s"] = sz[col] * sz.r
    for per, v in stats(sz, "pnl_s", col).items():
        rows.append({"variant": name, "period": per, **v, "avg_weight": sz.loc[sz.period == per, col].mean()})
R = pd.DataFrame(rows)
b0 = R[R.variant == "v1.2 (as is)"].set_index("period")
verdict = {}
for v in R.variant.unique()[1:]:
    g = R[R.variant == v].set_index("period")
    verdict[v] = bool(((g.total_R > b0.total_R) & (g.ret_dd > b0.ret_dd)).all())
tag = "2026 ONE-SHOT" if FINAL else "development 2019–2025"
md = [f"# v1.2: overnight extension and expected-R sizing — {tag}\n", __doc__.replace("\n", "  \n"),
      R.round(3).to_markdown(index=False), "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in verdict.items())]
out = config.REPORTS / ("v12_extend_and_size_2026.md" if FINAL else "v12_extend_and_size.md")
out.write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
