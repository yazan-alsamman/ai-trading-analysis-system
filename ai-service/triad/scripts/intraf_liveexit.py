"""INTRA-F LIVE-EXIT (docs/INTRAF_LIVEEXIT.md): FLIP / EXIT-MODEL / GIVEBACK early exits on the arm F picks.
usage: python scripts/intraf_liveexit.py --window design|test [--methods FLIP EXITMODEL GIVEBACK]
Writes reports/intraf_liveexit_<window>.md."""
import argparse
import json
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--window", choices=["design", "test"], required=True)
ap.add_argument("--methods", nargs="+", default=["FLIP", "EXITMODEL", "GIVEBACK"]); a = ap.parse_args()
P = config.DATA / "processed"
if a.window == "design":
    SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M"); END = "2026-01-01"
    BOOK, POOL = P / "intra_fx_armf_books.parquet", P / "intra_fx_armf_pool.parquet"
else:
    SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2026-01", "2026-11", freq="M"); END = "2026-11-06"
    BOOK, POOL = P / "intra_fx_step3_books.parquet", P / "intra_fx_step3_pool.parquet"
DSTOP = 15.0; REM_CUT = -0.10; P_CUT = 0.65; MIN_U = 0.5; CAP = 6
D = load(); bars = D["bars"]; idx = bars.index
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
spr = COST.effective_spread(bars["spread"]); A_ = D["A"]
SLIP_M, SLIP_S, COMM = COST.slip_market, COST.slip_stop, 2 * COST.commission_per_unit_side

R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
keep = (R0.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(L2.r_F15.to_numpy()) & (R0.entry_time < END).to_numpy()
R = R0[keep][["i", "side", "entry_idx", "entry_time"]].reset_index(drop=True); R["r_hold"] = L2.r_F15.to_numpy()[keep]
cal = cal_mod.load_all(); si = R.i.to_numpy()
fe = day_end_utc(D["day"][si]); nxt = next_news_utc(cal, idx[si] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
R["f"] = idx.searchsorted(pd.DatetimeIndex(fe), side="left").astype(np.int64)
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
m5i = bars.resample("5min", label="left", closed="left").agg({"open": "first"}).dropna().index
last_m1 = idx.searchsorted(m5i + pd.Timedelta(minutes=5), side="left") - 1
is5 = np.zeros(len(idx), np.bool_); ok = (last_m1 >= 0) & (last_m1 < len(idx)); is5[last_m1[ok]] = True
day = D["day"]; hi_s = pd.Series(h).groupby(day).cummax().shift(1).to_numpy().copy(); lo_s = pd.Series(l).groupby(day).cummin().shift(1).to_numpy().copy()
newday = np.r_[True, day[1:] != day[:-1]]; hi_s[newday] = np.nan; lo_s[newday] = np.nan


@njit(cache=True)
def panel(o, h, l, c, spr, is5, entry_i, side, force_i, D_, slip_m, slip_s, comm, min_u):
    """Hold path ($15 stop, no target) and every M5-close state with unrealised ≥ min_u. Returns per-trade (r_hold, exit bar)
    and per-state arrays (trade, bar, u, mfe, r_exit, giveback label)."""
    n = len(entry_i); rh = np.full(n, np.nan); xb = np.full(n, -1, np.int64)
    cap = 4_000_000; st_t = np.empty(cap, np.int64); st_j = np.empty(cap, np.int64); st_u = np.empty(cap); st_m = np.empty(cap)
    st_rx = np.empty(cap); ns = 0
    for t in range(n):
        e = entry_i[t]; s = side[t]; f = force_i[t]
        ep = o[e] + (spr[e] if s > 0 else 0.0) + s * slip_m; sl = ep - s * D_; mfe = 0.0; j = e; px = np.nan
        while j < len(o):
            if j >= f:
                px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip_m; break
            adv = l[j] if s > 0 else h[j] + spr[j]
            if s * (adv - sl) <= 0:
                px = sl - s * slip_s; break
            fav = h[j] if s > 0 else l[j] + spr[j]
            mfe = max(mfe, s * (fav - ep) / D_)
            if is5[j] and j + 1 < len(o) and j + 1 < f:
                u = s * ((c[j] if s > 0 else c[j] + spr[j]) - ep) / D_
                if u >= min_u and ns < cap:
                    pxe = o[j + 1] + (spr[j + 1] if s < 0 else 0.0) - s * slip_m
                    st_t[ns] = t; st_j[ns] = j; st_u[ns] = u; st_m[ns] = mfe; st_rx[ns] = (s * (pxe - ep) - comm) / D_; ns += 1
            j += 1
        if px == px:
            rh[t] = (s * (px - ep) - comm) / D_; xb[t] = j
    # giveback labels: from each state, entry price touched before a new high of mfe + 0.5R?
    gb = np.zeros(ns, np.int8)
    for q in range(ns):
        t = st_t[q]; e = entry_i[t]; s = side[t]; ep = o[e] + (spr[e] if s > 0 else 0.0) + s * slip_m
        tgt = ep + s * (st_m[q] + 0.5) * D_
        for j in range(st_j[q] + 1, xb[t] + 1):
            adv = l[j] if s > 0 else h[j] + spr[j]
            if s * (adv - ep) <= 0:
                gb[q] = 1; break
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (fav - tgt) >= 0:
                break
    return rh, xb, st_t[:ns], st_j[:ns], st_u[:ns], st_m[:ns], st_rx[:ns], gb


rh, xb, T_, J_, U_, M_, RX, GB = panel(o, h, l, c, spr, is5, R.entry_idx.to_numpy().astype(np.int64), R.side.to_numpy().astype(np.int64),
                                       R.f.to_numpy(), DSTOP, SLIP_M, SLIP_S, COMM, MIN_U)
chk = np.nanmax(np.abs(rh - R.r_hold.to_numpy()))
R["xb"] = xb; R["exit_time"] = idx[np.clip(xb, 0, len(idx) - 1)]
print("panel states", len(T_), "hold check", chk, flush=True)
S = pd.DataFrame({"t": T_, "j": J_, "u": U_, "mfe": M_, "r_exit": RX, "gb": GB})
S["rem"] = R.r_hold.to_numpy()[S.t] - S.r_exit
s_ = R.side.to_numpy()[S.t]; e_ = R.entry_idx.to_numpy()[S.t]; j = S.j.to_numpy()
for n_ in (5, 15, 60):
    S[f"mom{n_}"] = s_ * (c[j] - c[np.maximum(j - n_, 0)]) / A_[j]
S["giveback"] = S.mfe - S.u; S["held"] = j - e_; S["left"] = R.f.to_numpy()[S.t] - j
S["newext"] = np.where(s_ > 0, c[j] >= hi_s[j], c[j] <= lo_s[j]).astype(int); S["atr_ratio"] = A_[j] / A_[np.maximum(e_ - 1, 0)]
S["hour"] = idx[j].tz_convert("America/New_York").hour
MOM = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
MOM = MOM[MOM.family.isin(json.loads((P / "intra_fx_families_kept_parity.json").read_text()))]
tq = (idx[j] + pd.Timedelta(minutes=1)).as_unit("ns").asi8; cnt = {}
for sd in (1.0, -1.0):
    tt = np.sort(MOM[MOM.dir == sd].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
    cnt[sd] = np.searchsorted(tt, tq, "right") - np.searchsorted(tt, tq - 30 * 60_000_000_000, "right")
S["cons_same"] = np.where(s_ > 0, cnt[1.0], cnt[-1.0]); S["cons_opp"] = np.where(s_ > 0, cnt[-1.0], cnt[1.0])
FE = ["u", "mfe", "giveback", "held", "left", "mom5", "mom15", "mom60", "newext", "atr_ratio", "hour", "cons_same", "cons_opp"]
S["m"] = R.m.to_numpy()[S.t]; S["texit"] = R.exit_time.to_numpy()[S.t]
rng = np.random.default_rng(0); S["rk"] = rng.random(len(S))
S["rk"] = S.groupby("t").rk.rank(method="first")

# picks
BK = pd.read_parquet(BOOK); BK = BK[BK.book.str.startswith("ARM F") & BK.m.isin(TRADED)].copy()
key = pd.Series(np.arange(len(R)), index=pd.MultiIndex.from_arrays([R.i, R.side]))
BK["t"] = key.reindex(list(zip(BK.i, BK.side))).to_numpy()
assert BK.t.notna().all(); BK["t"] = BK.t.astype(int)
assert np.allclose(R.r_hold.to_numpy()[BK.t], BK.r.to_numpy(), atol=1e-6)
results = {"BASE (no early exit)": BK.r.to_numpy().copy()}
info = {}

if "FLIP" in a.methods:
    PL = pd.read_parquet(POOL)
    tdays = R.groupby("m").d.nunique(); thr = {}
    for M in TRADED:
        prev = PL[PL.m.isin([M - 3, M - 2, M - 1])].score.to_numpy(); prev = prev[np.isfinite(prev)]
        nd = int(tdays.reindex([M - 3, M - 2, M - 1]).fillna(0).sum())
        thr[M] = np.quantile(prev, 1 - min(7 * nd / len(prev), 1.0))
    PL = PL[PL.m.isin(TRADED)]; PL = PL[PL.score >= PL.m.map(thr)]
    opp = {sd: np.sort(PL[PL.side == sd].i.to_numpy()) for sd in (1, -1)}
    r_new = BK.r.to_numpy().copy(); nflip = 0
    for k, row in enumerate(BK.itertuples()):
        e = row.entry_idx; x = R.xb.iloc[row.t]; arr = opp[-row.side]
        q = np.searchsorted(arr, e, "left")
        if q < len(arr) and arr[q] + 1 < x:
            b_ = arr[q] + 1; s = row.side
            ep = o[e] + (spr[e] if s > 0 else 0.0) + s * SLIP_M
            pxe = o[b_] + (spr[b_] if s < 0 else 0.0) - s * SLIP_M
            r_new[k] = (s * (pxe - ep) - COMM) / DSTOP; nflip += 1
    results["FLIP"] = r_new; info["FLIP"] = f"{nflip} of {len(BK)} trades closed early"

for meth in [m_ for m_ in ("EXITMODEL", "GIVEBACK") if m_ in a.methods]:
    pred = np.full(len(S), np.nan)
    test_mask = S.t.isin(set(BK.t)).to_numpy()
    for M in SCORED:
        ms = M.start_time.tz_localize("UTC")
        tr = ((S.m >= M - 12) & (S.m < M) & (S.texit < ms) & (S.rk <= CAP)).to_numpy()
        te = test_mask & (S.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        if meth == "EXITMODEL":
            mdl = LGBMRegressor(**PARAMS, random_state=0).fit(S.loc[tr, FE], S.loc[tr, "rem"].clip(-4, 4))
            pred[te] = mdl.predict(S.loc[te, FE])
        else:
            mdl = LGBMClassifier(**PARAMS, random_state=0).fit(S.loc[tr, FE], S.loc[tr, "gb"])
            pred[te] = mdl.predict_proba(S.loc[te, FE])[:, 1]
        print(meth, M, "trained", int(tr.sum()), flush=True)
    S[f"p_{meth}"] = pred
    trig = (pred < REM_CUT) if meth == "EXITMODEL" else (pred >= P_CUT)
    first = S[trig & test_mask].sort_values("j").drop_duplicates("t").set_index("t")
    r_new = BK.r.to_numpy().copy(); hit = BK.t.isin(first.index).to_numpy()
    r_new[hit] = first.r_exit.reindex(BK.t[hit]).to_numpy()
    results[meth] = r_new; info[meth] = f"{hit.sum()} of {len(BK)} trades closed early"
    tm = S[test_mask & np.isfinite(pred)]
    if meth == "GIVEBACK" and len(tm):
        info[meth] += f"; test AUC-like mean p (y=1) {tm[tm.gb == 1][f'p_{meth}'].mean():.3f} vs (y=0) {tm[tm.gb == 0][f'p_{meth}'].mean():.3f}"
    if meth == "EXITMODEL" and len(tm):
        info[meth] += f"; corr(pred, rem) on test states {np.corrcoef(tm[f'p_{meth}'], tm.rem)[0, 1]:.3f}"

rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
lo = TRADED[0].start_time.date(); hi = min(pd.Timestamp(END).date() - pd.Timedelta(days=1), TRADED[-1].end_time.date())
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) if lo <= d <= hi)
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0)


def st(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"Sharpe": x.mean() / x.std() * np.sqrt(252), "ret/DD": x.sum() / abs(mdd), "maxDD": mdd, "tot": x.sum()}


out = []
for nm, r in results.items():
    d = pd.Series(r, index=BK.d.to_numpy()).groupby(level=0).sum().reindex(DATES, fill_value=0.0)
    out.append({"method": nm, "R": np.mean(r), "win %": 100 * np.mean(r > 0), "full stops %": 100 * np.mean(r <= -0.9),
                **{f"book {k}": v for k, v in st(d).items()}, **{f"portfolio {k}": v for k, v in st(0.25 * d + 0.5 * I5 + V12).items()}})
T = pd.DataFrame(out); b0 = T.iloc[0]
T["PASS"] = [None] + [bool(r_["portfolio Sharpe"] >= b0["portfolio Sharpe"] + 0.05 and r_["portfolio ret/DD"] > b0["portfolio ret/DD"])
                      for _, r_ in T.iloc[1:].iterrows()]
md = [f"# INTRA-F LIVE-EXIT — {a.window} ({TRADED[0]} → {hi})\n",
      f"Pre-registration: docs/INTRAF_LIVEEXIT.md. One run. {len(BK)} picks; panel states {len(S):,}; hold-path check max |diff| {chk:.1e}.\n",
      T.round(3).to_markdown(index=False), "\n" + "\n".join(f"- {k}: {v}" for k, v in info.items())]
(config.REPORTS / f"intraf_liveexit_{a.window}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
