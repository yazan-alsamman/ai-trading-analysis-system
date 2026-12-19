"""INTRA-F M8 (docs/INTRAF_M8.md): the user's M8 management on the arm F entries — replace (A) and second book (B).
One run. Writes reports/intraf_m8.md."""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
A25 = pd.read_parquet(P / "intra_fx_armf_books.parquet"); A26 = pd.read_parquet(P / "intra_fx_step3_books.parquet")
B = pd.concat([A25[A25.book.str.startswith("ARM F")], A26[A26.book.str.startswith("ARM F")]]).reset_index(drop=True)
cal = cal_mod.load_all()
sig_i = B.i.to_numpy()
fe = day_end_utc(D["day"][sig_i]); nxt = next_news_utc(cal, idx[sig_i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
fidx = idx.searchsorted(pd.DatetimeIndex(fe), side="left").astype(np.int64)

# M5 swings (identical to scripts/intra5_mgmt.py)
m5 = bars.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
last_m1 = idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1
hi5, lo5, cl5 = m5.high.to_numpy(), m5.low.to_numpy(), m5.close.to_numpy()
tr5 = np.maximum(hi5 - lo5, np.maximum(np.abs(hi5 - np.r_[np.nan, cl5[:-1]]), np.abs(lo5 - np.r_[np.nan, cl5[:-1]])))
atr5 = pd.Series(tr5).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().to_numpy()
n5 = len(m5); sw_lo = np.full(n5, np.nan); sw_hi = np.full(n5, np.nan); last_l, last_h = np.nan, np.nan
for j in range(4, n5):
    k = j - 2
    if lo5[k] <= min(lo5[k - 2], lo5[k - 1], lo5[k + 1], lo5[k + 2]):
        last_l = lo5[k]
    if hi5[k] >= max(hi5[k - 2], hi5[k - 1], hi5[k + 1], hi5[k + 2]):
        last_h = hi5[k]
    sw_lo[j], sw_hi[j] = last_l, last_h
is5 = np.full(len(idx), -1, np.int64); ok = (last_m1 >= 0) & (last_m1 < len(idx)); is5[last_m1[ok]] = np.flatnonzero(ok)


@njit(cache=True)
def sim(o, h, l, c, spr, entry_i, side, d, force_i, is5, hi5, lo5, sw_lo, sw_hi, atr5, slip_m, slip_s, comm_rt, use_m8):
    out = np.full(len(entry_i), np.nan)
    for t in range(len(entry_i)):
        e = entry_i[t]; s = side[t]; D_ = d[t]; f = force_i[t]
        ep = o[e] + (spr[e] if s > 0 else 0.0) + s * slip_m
        sl = ep - s * D_; armed = False; px = np.nan
        j = e
        while j < len(o):
            if j >= f:
                px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip_m; break
            adv = l[j] if s > 0 else h[j] + spr[j]
            if s * (adv - sl) <= 0:
                px = sl - s * slip_s; break
            k5 = is5[j]
            if use_m8 and k5 >= 0:
                fav = hi5[k5] if s > 0 else lo5[k5] + spr[j]
                if not armed and s * (fav - ep) >= D_:
                    armed = True
                    be = ep + s * (spr[j] + comm_rt)
                    if s * (be - sl) > 0:
                        sl = be
                if armed:
                    sw = sw_lo[k5] - 0.1 * atr5[k5] if s > 0 else sw_hi[k5] + 0.1 * atr5[k5] + spr[j]
                    if sw == sw and s * (sw - sl) > 0 and s * ((c[j] if s > 0 else c[j] + spr[j]) - sw) > 0:
                        sl = sw
            j += 1
        if px == px:
            out[t] = (s * (px - ep) - comm_rt) / D_
    return out


spr = COST.effective_spread(bars["spread"])
args = (bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(), spr,
        B.entry_idx.to_numpy().astype(np.int64), B.side.to_numpy().astype(np.int64), np.full(len(B), 15.0), fidx,
        is5, hi5, lo5, sw_lo, sw_hi, atr5, COST.slip_market, COST.slip_stop, 2 * COST.commission_per_unit_side)
B["r_M0"] = sim(*args, False); B["r_M8"] = sim(*args, True)
chk = np.corrcoef(B.r_M0, B.r)[0, 1]

rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
END = pd.Timestamp("2026-11-05").date()
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) if pd.Timestamp("2025-04-01").date() <= d <= END)
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0)
W = {"design 2025-04→12": (pd.Timestamp("2025-04-01").date(), pd.Timestamp("2025-12-31").date()), "test 2026-01→11-05": (pd.Timestamp("2026-01-01").date(), END)}
dm0 = B.groupby("d").r_M0.sum().reindex(DATES, fill_value=0.0); dm8 = B.groupby("d").r_M8.sum().reindex(DATES, fill_value=0.0)


def st(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"Sharpe": x.mean() / x.std() * np.sqrt(252), "ret/DD": x.sum() / abs(mdd), "maxDD": mdd, "tot": x.sum()}


out, verdict = [], {}
for wn, (a, b) in W.items():
    sel = [(a <= d <= b) for d in DATES]
    g = B[(B.d >= a) & (B.d <= b)]
    m0, m8 = dm0[sel], dm8[sel]; both = m0 + m8; both_s = both * (m0.std() / both.std())
    port = lambda x: 0.25 * x + 0.5 * I5[sel] + V12[sel]  # noqa: E731
    for nm, x, r in (("M0 (current)", m0, g.r_M0), ("M8", m8, g.r_M8), ("M0 + M8 (scaled to M0's vol)", both_s, None)):
        out.append({"window": wn, "book": nm, "R/trade": r.mean() if r is not None else np.nan,
                    "win %": 100 * (r > 0).mean() if r is not None else np.nan, **{f"book {k}": v for k, v in st(x).items()},
                    **{f"portfolio {k}": v for k, v in st(port(x)).items()}})
    verdict[wn] = {"corr M0-M8": m0.corr(m8),
                   "A": st(port(m8))["Sharpe"] > st(port(m0))["Sharpe"] and st(port(m8))["ret/DD"] > st(port(m0))["ret/DD"],
                   "B": m0.corr(m8) <= 0.5 and st(port(both_s))["Sharpe"] > st(port(m0))["Sharpe"] and st(port(both_s))["ret/DD"] > st(port(m0))["ret/DD"]}
T = pd.DataFrame(out); V = pd.DataFrame(verdict).T
A_ok, B_ok = bool(V.A.all()), bool(V.B.all())
md = ["# INTRA-F M8 — the user's M8 management on the arm F entries\n",
      f"Pre-registration: docs/INTRAF_M8.md. One run. Check: M0 re-simulated vs the book's R corr {chk:.4f}.\n",
      T.round(3).to_markdown(index=False), "\n", V.to_markdown(),
      f"\n**Use A (replace): {'PASS' if A_ok else 'FAIL'} · Use B (second book): {'PASS' if B_ok else 'FAIL'}**"]
(config.REPORTS / "intraf_m8.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
