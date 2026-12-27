"""DIFF4 screen (docs/DIFF4.md): four invented engines that should earn where TRIAD does not.
AFTERMATH / PIN / NIGHT SHIFT / REOPEN GAP, 12 variants, fixed gates. Writes reports/diff4_screen.md."""
import sys

import numpy as np
import pandas as pd
from dateutil.easter import easter
from numba import njit
from pandas.tseries.holiday import USFederalHolidayCalendar

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as CM  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RNG = np.random.default_rng(20261202)
NDRAW = 200
P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index; n = len(idx)
o, h, l, c, A = D["o"], D["h"], D["l"], D["c"], D["A"]
SPR = CM.effective_spread(bars["spread"])
COMM = 2 * CM.commission_per_unit_side
NYL = idx.tz_convert("America/New_York").tz_localize(None)
TDB = (NYL + pd.Timedelta(hours=6)).normalize()
NYMIN = (NYL.hour * 60 + NYL.minute).to_numpy()
DEV = (pd.Timestamp("2017-01-01"), pd.Timestamp("2024-01-01"))
CHK = (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-01-01"))
Y26 = (pd.Timestamp("2026-01-01"), pd.Timestamp("2027-01-01"))
G3 = (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-11-27"))


# ---------------------------------------------------------------- helpers
def ny_to_utc(local):
    return pd.DatetimeIndex(local).tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").tz_convert("UTC")


def at(ts, tol_min=10):
    """bar index of the first bar >= ts (UTC); -1 if missing or more than tol_min away."""
    ts = pd.DatetimeIndex(ts)
    out = np.full(len(ts), -1, dtype=np.int64)
    ok = ~ts.isna()
    k = idx.searchsorted(ts[ok])
    good = k < n
    kk = np.where(good, k, 0)
    good &= (idx[kk] - ts[ok]) <= pd.Timedelta(minutes=tol_min)
    out[np.flatnonzero(ok)[good]] = k[good]
    return out


@njit(cache=True)
def _sim(o, h, l, spr, ent, side, d, tdist, xbar, comm, sm, ss):
    m = ent.shape[0]
    R = np.full(m, np.nan); X = np.full(m, -1, dtype=np.int64); hit = np.zeros(m, dtype=np.int64)
    for q in range(m):
        k = ent[q]; s = side[q]; dd = d[q]
        if k < 1 or s == 0 or not dd > 0 or xbar[q] <= k:
            continue
        ref = o[k]
        e = ref + (spr[k] if s > 0 else 0.0) + s * sm
        stop = e - s * dd
        tgt = ref + s * tdist[q] if tdist[q] > 0 else np.nan
        px = np.nan; j = k
        while j < xbar[q]:
            if s > 0:
                if l[j] <= stop:
                    px = stop - ss; hit[q] = -1; break
                if tdist[q] > 0 and h[j] >= tgt:
                    px = tgt; hit[q] = 1; break
            else:
                if h[j] + spr[j] >= stop:
                    px = stop + ss; hit[q] = -1; break
                if tdist[q] > 0 and l[j] + spr[j] <= tgt:
                    px = tgt; hit[q] = 1; break
            j += 1
        if np.isnan(px):
            j = xbar[q]
            px = o[j] + (spr[j] if s < 0 else 0.0) - s * sm
        R[q] = (s * (px - e) - comm) / dd
        X[q] = j
    return R, X, hit


def sim(T, spr=None):
    """T: DataFrame with k, side, d, tdist, xb. Returns copy with R, x, hit."""
    spr = SPR if spr is None else spr
    R, X, H = _sim(o, h, l, spr, T.k.to_numpy(np.int64), T.side.to_numpy(np.int64), T.d.to_numpy(float),
                   T.tdist.to_numpy(float), T.xb.to_numpy(np.int64), COMM, CM.slip_market, CM.slip_stop)
    return T.assign(R=R, x=X, hit=H)


def one_at_a_time(T):
    T = T.dropna(subset=["R"]).sort_values("k")
    keep, last = [], -1
    for i, k, x in zip(T.index, T.k.to_numpy(), T.x.to_numpy()):
        if k > last:
            keep.append(i); last = x
    return T.loc[keep]


def run(T, spr=None):
    T = T[(T.k > 0) & (T.xb > T.k) & np.isfinite(T.d) & (T.d > 0)].copy()
    T["td"] = TDB[T.k.to_numpy()]
    return one_at_a_time(sim(T, spr))


def per(T, a, b):
    return T[(T.td >= a) & (T.td < b)]


def rand_side(T):
    """same entries, random side, target distance mirrored; returns array of DEV+CHECK totals."""
    G = per(T, DEV[0], CHK[1])
    out = np.empty(NDRAW)
    for z in range(NDRAW):
        out[z] = sim(G.assign(side=RNG.choice([-1, 1], len(G)))).R.sum()
    return out


def sample_ctrl(C, nreal):
    """C: simulated control trades (DEV+CHECK). 200 draws of nreal trades, totals."""
    C = per(C, DEV[0], CHK[1]).R.to_numpy()
    if len(C) == 0 or nreal == 0:
        return np.full(NDRAW, np.nan)
    return np.array([RNG.choice(C, nreal, replace=len(C) < nreal).sum() for _ in range(NDRAW)])


# ---------------------------------------------------------------- TRIAD daily (LEVELS-R units)
def td_of(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


v12 = pd.read_parquet(P / "v12_daily_R.parquet").v12_R
v12.index = pd.to_datetime(v12.index).normalize()
i5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
tr = pd.Series(0.5 * i5.r_tp2.to_numpy(), index=td_of(i5.entry_time)).groupby(level=0).sum()
sw = pd.read_parquet(P / "regime_gate_swarm_books.parquet")
sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
swr = pd.Series(0.25 * sw.r.to_numpy(), index=td_of(sw.entry_time)).groupby(level=0).sum()
TRI = pd.concat([v12, tr, swr], axis=1).fillna(0.0).sum(axis=1)
TRI = TRI[(TRI.index >= G3[0]) & (TRI.index < G3[1])]


def diff_stats(T):
    d = per(T, *G3).groupby("td").R.sum()
    U = d.index.union(TRI.index)
    d_, t_ = d.reindex(U, fill_value=0.0), TRI.reindex(U, fill_value=0.0)
    return d_.corr(t_), d_[t_ < 0].sum()


# ---------------------------------------------------------------- daily table
g = pd.DataFrame({"td": TDB, "i": np.arange(n)}).groupby("td").i
day = pd.DataFrame({"i0": g.first(), "i1": g.last(), "nb": g.size()})
day = day[(day.nb >= 600) & (day.index.dayofweek < 5)]
day["O"] = o[day.i0]; day["C"] = c[day.i1]
hl = pd.DataFrame({"td": TDB, "h": h, "l": l}).groupby("td").agg(H=("h", "max"), L=("l", "min"))
day = day.join(hl)
day = day[(day.index >= pd.Timestamp("2016-10-01"))]

# ================================================================ 1. AFTERMATH
rng_ = day.H - day.L
m20 = rng_.rolling(20).mean().shift(1)
body = day.C - day.O
big = (rng_ >= 1.5 * m20) & (body.abs() >= 0.6 * rng_) & (((body > 0) & (day.C >= day.L + 0.8 * rng_)) |
                                                          ((body < 0) & (day.C <= day.H - 0.2 * rng_)))
nxt = pd.DataFrame({"big": big.shift(1).fillna(False).astype(bool), "dprev": np.sign(body.shift(1))}, index=day.index).dropna()
nxt = nxt[nxt.dprev != 0]


def aftermath_trades(days, hour, minute, sgn):
    ent = at(ny_to_utc(days.index + pd.Timedelta(hours=hour, minutes=minute)))
    xb = at(ny_to_utc(days.index + pd.Timedelta(hours=16, minutes=55)), 60)
    T = pd.DataFrame({"k": ent, "side": (sgn * days.dprev).astype(int).to_numpy(), "xb": xb})
    T["d"] = A[np.maximum(T.k - 1, 0)] * 1.0; T["tdist"] = 0.0
    return run(T)


# ================================================================ 2. PIN
hol = set(USFederalHolidayCalendar().holidays("2016-01-01", "2026-12-31").normalize())
hol |= {pd.Timestamp(easter(y)) - pd.Timedelta(days=2) for y in range(2016, 2027)}
bd = pd.DatetimeIndex([x for x in pd.bdate_range("2016-10-01", "2026-11-25") if x not in hol])
pin_win, ctl_win = [], []
for (yy, mm), grp in pd.Series(bd, index=bd).groupby([bd.year, bd.month]):
    days = list(grp)
    if len(days) < 10:
        continue
    pe = len(days) - 4                                          # position of E (4th-last business day)
    if pe < 1:
        continue
    pin_win.append((days[pe - 1], days[pe]))
    excl = set(days[max(pe - 3, 0):pe + 2])
    for p in range(1, len(days)):
        if days[p] not in excl and days[p - 1] not in excl:
            ctl_win.append((days[p - 1], days[p]))


def pin_trades(wins, G):
    rows = []
    for d1, d2 in wins:
        for dd, last_chk, xh, xm in ((d1, 16 * 60 + 30, 16, 55), (d2, 13 * 60, 13, 30)):
            chks = [dd + pd.Timedelta(minutes=mm_) for mm_ in range(8 * 60 + 30, last_chk + 1, 30)]
            ks = at(ny_to_utc(chks))
            xb = at(ny_to_utc([dd + pd.Timedelta(hours=xh, minutes=xm)]), 60)[0]
            for k in ks:
                if k < 1:
                    continue
                px = c[k - 1]; K = np.round(px / G) * G; x = px - K; a = A[k - 1]
                if not np.isfinite(a) or abs(x) < 0.5 * a:
                    continue
                s = -int(np.sign(x)); td_ = s * (K - o[k])
                if td_ <= 0:
                    continue
                rows.append((k, s, a, td_, xb, d2))
    T = pd.DataFrame(rows, columns=["k", "side", "d", "tdist", "xb", "E"])
    return run(T)


# ================================================================ 3. NIGHT SHIFT
nd = day[day.index >= pd.Timestamp("2016-11-01")].copy()
nd["prev"] = nd.index.to_series().shift(1)
nd = nd.dropna(subset=["prev"])
kN = at(pd.DatetimeIndex(nd.index).tz_localize("UTC") + pd.Timedelta(hours=1))
xN = at(pd.DatetimeIndex(nd.index).tz_localize("UTC") + pd.Timedelta(hours=7, minutes=30), 60)
rF = at(ny_to_utc(nd.index - pd.Timedelta(days=1) + pd.Timedelta(hours=18, minutes=5)), 30)
pv = pd.DatetimeIndex(nd.prev)
e8 = at(ny_to_utc(pv + pd.Timedelta(hours=8)))
e16 = at(ny_to_utc(pv + pd.Timedelta(hours=16, minutes=54)), 10)
sigF = np.where((kN > 0) & (rF > 0), np.sign(o[np.maximum(kN, 0)] - o[np.maximum(rF, 0)]), 0)
sigE = np.where((e8 > 0) & (e16 > 0), np.sign(c[np.maximum(e16, 0)] - o[np.maximum(e8, 0)]), 0)
mon = (nd.index.dayofweek == 0)


def night_trades(sig, sgn):
    T = pd.DataFrame({"k": kN, "side": (sgn * sig).astype(int), "xb": xN, "mon": mon})
    T["d"] = A[np.maximum(T.k - 1, 0)] * 1.0; T["tdist"] = 0.0
    T = T[T.side != 0]
    return run(T)


# ================================================================ 4. REOPEN GAP
gd = day.copy()
gd["prev_i1"] = gd.i1.shift(1)
gd = gd.dropna(subset=["prev_i1"])
pi1 = gd.prev_i1.astype(int).to_numpy()
ok_prev = NYMIN[pi1] >= 16 * 60 + 50
r0 = gd.i0.to_numpy()
ok_re = (NYMIN[r0] >= 18 * 60) & (NYMIN[r0] <= 18 * 60 + 10)
kG = at(idx[r0] + pd.Timedelta(minutes=5))
reopen_local = NYL[r0].normalize()
xG = at(ny_to_utc(reopen_local + pd.Timedelta(hours=21)), 60)
wkend = (gd.index.dayofweek == 0)


def gap_rows(k, P0, xb, kk, extra):
    a = A[np.maximum(k - 1, 0)]; gg = o[np.maximum(k, 0)] - P0
    T = pd.DataFrame({"k": k, "side": -np.sign(gg).astype(int), "d": 0.5 * a, "tdist": np.abs(gg), "xb": xb, **extra})
    return T[(k > 0) & np.isfinite(a) & (np.abs(gg) >= kk * a) & (gg != 0)]


def gap_trades(kk, spr=None):
    m = ok_prev & ok_re
    T = gap_rows(kG[m], c[pi1[m]], xG[m], kk, {"wk": wkend[m]})
    return run(T, spr)


def gap_ctrl(kk):
    out = []
    wd = day.index
    for hh in (2, 10, 13):
        k = at(ny_to_utc(wd + pd.Timedelta(hours=hh, minutes=5)))
        p = at(ny_to_utc(wd + pd.Timedelta(hours=hh, minutes=5) - pd.Timedelta(minutes=66)))
        xb = at(ny_to_utc(wd + pd.Timedelta(hours=hh + 3, minutes=5)), 60)
        m = (k > 0) & (p > 0)
        out.append(gap_rows(k[m], c[p[m]], xb[m], kk, {}))
    C = pd.concat(out, ignore_index=True)
    C["td"] = TDB[C.k.to_numpy()]
    return sim(C).dropna(subset=["R"])          # control trades pooled (each a separate hour -> no one-at-a-time)


# ================================================================ evaluate
def judge(name, T, ctrl_tot=None, ctrl_label="", extra=None):
    dv, ck, y6 = per(T, *DEV), per(T, *CHK), per(T, *Y26)
    G = per(T, DEV[0], CHK[1])
    rs = rand_side(T)
    corr, lose = diff_stats(T)
    tstat = G.R.mean() / G.R.std() * np.sqrt(len(G)) if len(G) > 2 else np.nan
    g1 = dv.R.mean() > 0 and ck.R.mean() > 0
    g2 = G.R.sum() > np.quantile(rs, 0.95)
    g2b = (G.R.sum() > np.nanquantile(ctrl_tot, 0.95)) if ctrl_tot is not None and np.all(np.isfinite(ctrl_tot)) else None
    g3 = (corr <= 0.10) and (lose > 0)
    g4 = len(G) >= 80
    if g1 and g2 and (g2b is not False) and g3 and g4:
        v = "PASS"
    elif g2 and g3 and g4:
        v = "NEAR"
    else:
        v = "FAIL"
    r = {"variant": name, "n DEV": len(dv), "R DEV": dv.R.mean(), "n CHK": len(ck), "R CHK": ck.R.mean(),
         "t D+C": tstat, "win% D+C": (G.R > 0).mean() * 100, "total D+C": G.R.sum(), "rand-side q95": np.quantile(rs, 0.95),
         f"ctrl q95": (np.nanquantile(ctrl_tot, 0.95) if ctrl_tot is not None else np.nan),
         "corr TRIAD 24-26": corr, "R on TRIAD lose days": lose, "n 2026": len(y6), "R 2026": y6.R.mean(),
         "total 2026": y6.R.sum(), "G1": g1, "G2": g2, "G2b": g2b, "G3": g3, "G4": g4, "verdict": v}
    if extra:
        r.update(extra)
    print(name, v, {k_: (round(x, 3) if isinstance(x, float) else x) for k_, x in r.items() if k_ != "variant"}, flush=True)
    return r


rows, notes = [], []

# 1. AFTERMATH
bigd, ordd = nxt[nxt.big], nxt[~nxt.big]
print("big days:", len(bigd), "ordinary:", len(ordd))
for hh, mm, lab in ((3, 0, "A3"), (9, 30, "A9")):
    for sgn, sn in ((1, "CONT"), (-1, "REV")):
        T = aftermath_trades(bigd, hh, mm, sgn)
        C = aftermath_trades(ordd, hh, mm, sgn)
        rows.append(judge(f"AFTERMATH {lab}-{sn}", T, sample_ctrl(C, len(per(T, DEV[0], CHK[1]))),
                          extra={"ctrl R/trade": per(C, DEV[0], CHK[1]).R.mean()}))

# 2. PIN
print("expiry windows:", len(pin_win), "control windows:", len(ctl_win))
for G_ in (25.0, 50.0):
    T = pin_trades(pin_win, G_)
    C = pin_trades(ctl_win, G_)
    nw = len(set(per(T, DEV[0], CHK[1]).E))
    # control: draw the same number of windows, sum their trades
    Cg = per(C, DEV[0], CHK[1]); byw = Cg.groupby("E").R.sum()
    allw = pd.Series(0.0, index=pd.Index(sorted({w[1] for w in ctl_win if DEV[0] <= w[1] < CHK[1]})))
    byw = allw.add(byw, fill_value=0.0)
    nwin_real = len([w for w in pin_win if DEV[0] <= w[1] < CHK[1]])
    ctot = np.array([RNG.choice(byw.to_numpy(), nwin_real, replace=False).sum() for _ in range(NDRAW)])
    rows.append(judge(f"PIN P{int(G_)}", T, ctot, extra={"ctrl R/trade": Cg.R.mean(), "target hit %": (T.hit == 1).mean() * 100,
                                                        "windows traded": nw}))

# 3. NIGHT SHIFT
for sig, sl in ((sigF, "F"), (sigE, "E")):
    for sgn, sn in ((1, "CONT"), (-1, "REV")):
        Tall = night_trades(sig, sgn)
        T = Tall[~Tall.mon.astype(bool)]
        AL = night_trades(np.ones(len(sigF)), 1); AL = AL[~AL.mon.astype(bool)]
        al_tot = per(AL, DEV[0], CHK[1]).R.sum() * len(per(T, DEV[0], CHK[1])) / max(len(per(AL, DEV[0], CHK[1])), 1)
        M = Tall[Tall.mon.astype(bool)]
        rows.append(judge(f"NIGHT {sl}-{sn}", T, np.full(NDRAW, al_tot),
                          extra={"ctrl R/trade": per(AL, DEV[0], CHK[1]).R.mean(), "Monday n": len(M), "Monday R": M.R.mean()}))

# 4. REOPEN GAP
for kk, lab in ((0.15, "G15"), (0.30, "G30")):
    T = gap_trades(kk)
    C = gap_ctrl(kk)
    T2 = gap_trades(kk, SPR * 2)
    W = T[T.wk.astype(bool)]
    rows.append(judge(f"GAP {lab}", T, sample_ctrl(C, len(per(T, DEV[0], CHK[1]))),
                      extra={"ctrl R/trade": per(C, DEV[0], CHK[1]).R.mean(), "target hit %": (T.hit == 1).mean() * 100,
                             "weekend n": len(W), "weekend R": W.R.mean(), "R spread x2 D+C": per(T2, DEV[0], CHK[1]).R.mean()}))

R = pd.DataFrame(rows)
R.to_csv(config.REPORTS / "diff4_screen.csv", index=False)
cols1 = ["variant", "n DEV", "R DEV", "n CHK", "R CHK", "t D+C", "win% D+C", "total D+C", "rand-side q95", "ctrl q95",
         "ctrl R/trade", "verdict"]
cols2 = ["variant", "corr TRIAD 24-26", "R on TRIAD lose days", "n 2026", "R 2026", "total 2026", "G1", "G2", "G2b", "G3", "G4"]
cols3 = ["variant", "target hit %", "windows traded", "Monday n", "Monday R", "weekend n", "weekend R", "R spread x2 D+C"]
md = ["# DIFF4 screen — four invented engines vs TRIAD\n",
      "Pre-registration: docs/DIFF4.md (written before the run). FxPro Raw costs, R per planned stop. DEV 2017–23, CHK 2024–25, "
      "2026 = third look (seen data). TRIAD daily = v1.2 + 0.5 TREND + 0.25 SWARM proxy.\n",
      "## Edge and placebos\n", R[cols1].round(3).to_markdown(index=False),
      "\n## Difference vs TRIAD and gates\n", R[cols2].round(3).to_markdown(index=False),
      "\n## Extra diagnostics\n", R[[x for x in cols3 if x in R]].round(3).to_markdown(index=False)]
(config.REPORTS / "diff4_screen.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
