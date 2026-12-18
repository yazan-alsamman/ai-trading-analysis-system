"""Pullback, the trader's version (plan gold_ai/plans/PULLBACK_TRADER_PLAN.md, frozen).

Move A -> B on M1 wicks from the last confirmed M5 zigzag pivot; B made within 15 min; 0.5-2 ATR_H1.
E1 at market after a >= 25% pullback (close still above 38.2%); E2 = 2x limit at 38.2%; stop at A; target B + 4.5% of
the move, shared. Forced close at flat. Random-minute control and a reproduction check against the trader's baskets.
Run: python -m gold_ai.experiments.pullback_trader [trader_baskets.parquet]
"""
from __future__ import annotations

import sys

import numba
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .cand_families2 import trend_sign
from .cand_lab import entries_ok, load
from .pullback import _exit_check, leg_arrays, stats

PLAN = PKG / "plans" / "PULLBACK_TRADER_PLAN.md"
OUT = PKG / "datasets" / "pullback_trader"
KS, E1S = (0.5, 1.0), (0.15, 0.25, 0.35)
MAIN = (0.5, 0.25, True, False)          # k, e1, use E2, trend filter
FOCUS = ("2024-01-01", "2026-12-31")
LMIN, LMAX, BAGE, FIB2, EXT = 0.5, 2.0, 15, 0.382, 0.045


@numba.njit(cache=True)
def _scan(h, l, c, atr, trend, ok, iS_up, iS_dn, e1, use_trend):
    n = len(c)
    cur = np.array([-9.0, -9.0])
    A = np.zeros(2); iA = np.zeros(2, np.int64); B = np.zeros(2); iB = np.zeros(2, np.int64)
    used = np.array([-1, -1], np.int64)
    om = np.empty(n, np.int64); os_ = np.empty(n, np.int64); oA = np.empty(n); oB = np.empty(n)
    k = 0
    for m in range(n):
        for q in range(2):
            s = 1 if q == 0 else -1
            iS = iS_up[m] if q == 0 else iS_dn[m]
            if not (iS == iS) or iS < 0:
                cur[q] = -9.0
                continue
            if iS != cur[q]:
                cur[q] = iS
                st = max(int(iS) - 4, 0)
                if s == 1:
                    a_, ia_ = l[st], st
                    for x in range(st, m + 1):
                        if l[x] < a_:
                            a_, ia_ = l[x], x
                    b_, ib_ = h[ia_], ia_
                    for x in range(ia_, m + 1):
                        if h[x] > b_:
                            b_, ib_ = h[x], x
                else:
                    a_, ia_ = h[st], st
                    for x in range(st, m + 1):
                        if h[x] > a_:
                            a_, ia_ = h[x], x
                    b_, ib_ = l[ia_], ia_
                    for x in range(ia_, m + 1):
                        if l[x] < b_:
                            b_, ib_ = l[x], x
                A[q], iA[q], B[q], iB[q] = a_, ia_, b_, ib_
            else:
                if s == 1:
                    if l[m] < A[q]:
                        A[q], iA[q], B[q], iB[q] = l[m], m, h[m], m
                    elif h[m] > B[q]:
                        B[q], iB[q] = h[m], m
                else:
                    if h[m] > A[q]:
                        A[q], iA[q], B[q], iB[q] = h[m], m, l[m], m
                    elif l[m] < B[q]:
                        B[q], iB[q] = l[m], m
            if not ok[m] or iB[q] == used[q]:
                continue
            if use_trend and trend[m] != s:
                continue
            leg = s * (B[q] - A[q])
            a = atr[m]
            if not (leg >= LMIN * a and leg <= LMAX * a) or m - iB[q] > BAGE:
                continue
            r = s * (B[q] - c[m]) / leg
            if r >= e1 and s * (c[m] - (B[q] - s * FIB2 * leg)) > 0:
                om[k], os_[k], oA[k], oB[k] = m, s, A[q], B[q]
                k += 1
                used[q] = iB[q]
    return om[:k], os_[:k], oA[:k], oB[:k]


def find_setups(b, legs, tr, ok, e1, use_trend) -> pd.DataFrame:
    h, l, c = (b[x].to_numpy(np.float64) for x in ("high", "low", "close"))
    a = b["atr"].to_numpy(np.float64)
    m, s, A, B = _scan(h, l, c, a, np.nan_to_num(tr), ok, legs[(1, "iS")], legs[(-1, "iS")], e1, use_trend)
    leg = s * (B - A)
    return pd.DataFrame({"m": m, "side": s, "A": A, "B": B, "leg_atr": leg / a[m], "stop": A,
                         "lvl2": B - s * FIB2 * leg, "tgt": B + s * EXT * leg})


@numba.njit(cache=True)
def basket(o, h, l, spr, t, flat, m1, s, stop, lvl2, tgt, use2, comm):
    n = len(o)
    j1 = m1 + 1
    nan = np.nan
    f1 = o[j1] + spr[j1] if s > 0 else o[j1]
    R1 = s * (f1 - stop)
    if not (R1 > 0) or not (s * (tgt - f1) > 0):
        return nan, nan, nan, 0, -1, nan, nan, nan, nan
    end = flat[j1]
    open1, open2, filled2 = True, False, False
    f2, x1, x2 = nan, nan, nan
    fb = -1
    last = -1
    for i in range(j1, n):
        if i > j1 and t[i] >= end:
            px = o[i] if s > 0 else o[i] + spr[i]
            if open1:
                x1, open1 = px, False
            if open2:
                x2, open2 = px, False
            last = i
            break
        if use2 and not filled2 and open1:
            if s > 0 and l[i] + spr[i] <= lvl2:
                f2 = min(lvl2, o[i] + spr[i])
                filled2, open2, fb = True, True, i
            elif s < 0 and h[i] >= lvl2:
                f2 = max(lvl2, o[i])
                filled2, open2, fb = True, True, i
        if open1:
            hit, px, w = _exit_check(i, j1, s, o, h, l, spr, stop, tgt)
            if hit:
                x1, open1, last = px, False, i
        if open2:
            if i == fb:
                if s > 0 and l[i] <= stop:
                    x2, open2, last = (stop if o[i] > stop else o[i]), False, i
                elif s < 0 and h[i] + spr[i] >= stop:
                    x2, open2, last = (stop if o[i] + spr[i] < stop else o[i] + spr[i]), False, i
            else:
                hit, px, w = _exit_check(i, fb, s, o, h, l, spr, stop, tgt)
                if hit:
                    x2, open2, last = px, False, i
        if not open1 and not open2:
            break
    if open1 or open2:
        return nan, nan, nan, 0, -1, nan, nan, nan, nan
    p1 = s * (x1 - f1) - comm
    if filled2:
        p2 = s * (x2 - f2) - comm
        return (p1 + 2 * p2) / R1, p1 / R1, p2 / (s * (f2 - stop)), 2, last, p1 + 2 * p2, f1, f2, x2
    return p1 / R1, p1 / R1, nan, 1, last, p1, f1, f2, x2


@numba.njit(cache=True)
def run(o, h, l, spr, t, flat, ms, ss, stops, l2s, tgts, use2, comm):
    n = len(ms)
    R = np.full(n, np.nan); r1 = np.full(n, np.nan); r2 = np.full(n, np.nan); usd = np.full(n, np.nan)
    ne = np.zeros(n, np.int64)
    for q in range(n):
        res = basket(o, h, l, spr, t, flat, ms[q], ss[q], stops[q], l2s[q], tgts[q], use2, comm)
        R[q], r1[q], r2[q], ne[q], usd[q] = res[0], res[1], res[2], res[3], res[5]
    return R, r1, r2, ne, usd


def rewalk(A, m1, s, stop, lvl2, tgt, comm):
    """Plain Python, same rules. Returns basket R."""
    o, h, l, spr, t, flat = A
    j1 = m1 + 1
    f1 = o[j1] + spr[j1] if s > 0 else o[j1]
    R1 = s * (f1 - stop)
    bid = lambda x, i: x if s > 0 else x + spr[i]
    pos = {1: {"f": f1, "j": j1, "x": None}}
    i = j1
    while True:
        if i > j1 and t[i] >= flat[j1]:
            for p in pos.values():
                if p["x"] is None:
                    p["x"] = bid(o[i], i)
            break
        if 2 not in pos and pos[1]["x"] is None:
            if (s > 0 and l[i] + spr[i] <= lvl2) or (s < 0 and h[i] >= lvl2):
                pos[2] = {"f": min(lvl2, o[i] + spr[i]) if s > 0 else max(lvl2, o[i]), "j": i, "x": None, "fillbar": i}
        for k, p in pos.items():
            if p["x"] is not None:
                continue
            O, H, L = bid(o[i], i), bid(h[i], i), bid(l[i], i)
            hit_stop_open = i > p["j"] and s * (O - stop) <= 0
            hit_stop = s * ((L if s > 0 else H) - stop) <= 0
            if k == 2 and i == p.get("fillbar"):
                if hit_stop:
                    p["x"] = stop if s * (O - stop) > 0 else O
                continue
            if hit_stop_open:
                p["x"] = O
            elif hit_stop:
                p["x"] = stop
            elif i > p["j"] and s * (O - tgt) >= 0:
                p["x"] = O
            elif s * ((H if s > 0 else L) - tgt) >= 0:
                p["x"] = tgt
        if all(p["x"] is not None for p in pos.values()):
            break
        i += 1
    pnl = sum((1 if k == 1 else 2) * (s * (p["x"] - p["f"]) - comm) for k, p in pos.items())
    return pnl / R1, len(pos)


def main(trader_path: str | None = None) -> None:
    sha = verify(PLAN)
    log_run("PULLBACK_TRADER", "started", plan=sha[:12])
    OUT.mkdir(parents=True, exist_ok=True)
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    c = b["close"].to_numpy(np.float64)
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    ok = entries_ok(b, np.arange(len(b)))
    tr = trend_sign(b, "4h")
    atr = b["atr"].to_numpy()
    tday = pd.to_datetime(b["tday"].to_numpy())
    alld = pd.DatetimeIndex(sorted(tday.unique()))
    legs = {k: leg_arrays(b, k) for k in KS}
    lines = []

    # cut test
    cut = int(b.index.searchsorted(pd.Timestamp("2025-03-14 12:00", tz="UTC")))
    bc = b.iloc[:cut].copy()
    full = find_setups(b, legs[0.5], tr, ok, 0.25, False)
    part = find_setups(bc, leg_arrays(bc, 0.5), trend_sign(bc, "4h"), entries_ok(bc, np.arange(len(bc))), 0.25, False)
    lo = cut - 1440 * 60
    f = full[(full.m < cut - 2) & (full.m > lo)].reset_index(drop=True)
    p = part[(part.m < cut - 2) & (part.m > lo)].reset_index(drop=True)
    same = len(f) == len(p) and np.allclose(f.to_numpy(float), p.to_numpy(float), equal_nan=True)
    lines.append(f"cut test: {len(f)} setups in the 60 days before 2025-03-14, identical = {same}")
    print(lines[-1], flush=True)
    if not same:
        raise SystemExit("cut test failed")

    rows, store = [], {}
    for k in KS:
        for e1 in E1S:
            for use_tr in (False, True):
                st = find_setups(b, legs[k], tr, ok, e1, use_tr)
                for use2 in (True, False):
                    R, r1, r2, ne, usd = run(o, h, l, spr, t, flat, st.m.to_numpy(), st.side.to_numpy(),
                                             st.stop.to_numpy(), st.lvl2.to_numpy(), st.tgt.to_numpy(), use2, comm)
                    d = st.assign(R=R, r1=r1, r2=r2, ne=ne, usd=usd, t=tday[st.m.to_numpy() + 1]).dropna(subset=["R"])
                    key = (k, e1, use2, use_tr)
                    if key == MAIN:
                        store["main"] = d
                    if key == (0.5, 0.25, False, False):
                        store["e1only"] = d
                    for wn, (a_, z_) in {"2024-26": FOCUS, "2016-26": ("2016-01-01", "2026-12-31")}.items():
                        q = d[(d.t >= a_) & (d.t <= z_)]
                        rows.append({"k": k, "e1": e1, "E2": "E1+E2" if use2 else "E1 only",
                                     "trend": "H4 trend" if use_tr else "no filter", "window": wn,
                                     **stats(q, alld[(alld >= a_) & (alld <= z_)]), "usd/basket": q.usd.mean()})
        print("k", k, "done", flush=True)
    G = pd.DataFrame(rows)
    G.to_csv(REPORTS / "pullback_trader_grid.csv", index=False)
    for nm, d in store.items():
        d.to_parquet(OUT / f"{nm}.parquet")
    main_d = store["main"]

    # before costs (zero spread and commission), main config
    z = np.zeros_like(spr)
    R0, *_ = run(o, h, l, z, t, flat, main_d.m.to_numpy(), main_d.side.to_numpy(), main_d.stop.to_numpy(),
                 main_d.lvl2.to_numpy(), main_d.tgt.to_numpy(), True, 0.0)
    f24 = (main_d.t >= FOCUS[0]).to_numpy()
    lines.append(f"main config before costs: 2024-26 R/basket {np.nanmean(R0[f24]):.4f}, 2016-26 {np.nanmean(R0):.4f}")

    # independent re-walk
    arrs = (o, h, l, spr, t, flat)
    pick = main_d.sample(500, random_state=4)
    okc = sum(np.isclose(rewalk(arrs, int(r.m), int(r.side), r.stop, r.lvl2, r.tgt, comm)[0], r.R, atol=1e-9)
              for _, r in pick.iterrows())
    lines.append(f"independent re-walk: {okc} of 500 baskets identical")

    # random-minute control
    valid = np.flatnonzero(ok & np.isfinite(atr))
    bym = pd.Series(valid).groupby(tday[valid + 1].to_period("M").to_numpy()).apply(np.asarray).to_dict()
    rnd = []
    for nm, use2 in (("main", True), ("e1only", False)):
        real = store[nm]
        cm = c[real.m.to_numpy()]
        am = atr[real.m.to_numpy()]
        ds = real.side * (cm - real.stop) / am
        d2 = real.side * (cm - real.lvl2) / am
        dt = real.side * (real.tgt - cm) / am
        rm = real.t.dt.to_period("M").to_numpy()
        for k_ in range(20):
            g = np.random.default_rng(700 + k_)
            mm = np.array([g.choice(bym[x]) for x in rm])
            ss = g.choice([-1, 1], len(mm)).astype(np.int64)
            R, r1, r2, ne, usd = run(o, h, l, spr, t, flat, mm, ss, c[mm] - ss * ds.to_numpy() * atr[mm],
                                     c[mm] - ss * d2.to_numpy() * atr[mm], c[mm] + ss * dt.to_numpy() * atr[mm], use2, comm)
            d = pd.DataFrame({"m": mm, "side": ss, "R": R, "r1": r1, "r2": r2, "ne": ne, "t": tday[mm + 1]}).dropna(subset=["R"])
            rnd.append({"set": nm, "draw": k_, **stats(d[d.t >= FOCUS[0]], alld[alld >= FOCUS[0]])})
    Rn = pd.DataFrame(rnd)
    Rn.to_csv(REPORTS / "pullback_trader_random.csv", index=False)

    # reproduction of the trader's baskets
    if trader_path:
        T = pd.read_parquet(trader_path)
        T = T[T.t < "2026-11-05 20:00"]
        srv = pd.DatetimeIndex(b["srv"])
        ent = pd.DataFrame({"te": srv[main_d.m.to_numpy() + 1], "side": main_d.side.to_numpy(), "R": main_d.R.to_numpy()})
        hit, pairs = 0, []
        for _, r in T.iterrows():
            w = ent[(ent.side == r.side) & ((ent.te - r.t.floor("min")).abs() <= pd.Timedelta(minutes=5))]
            if len(w):
                hit += 1
                pairs.append((r.R_norm, w.R.iloc[0]))
        pr = np.array(pairs)
        cnt = ((ent.te >= T.t.min().floor("D")) & (ent.te <= T.t.max())).sum()
        lines.append(f"reproduction: {hit} of {len(T)} trader baskets have a main-config basket on the same side within 5 min; "
                     f"our baskets in that window: {cnt}; trader R mean on matched {pr[:, 0].mean():.3f} vs ours "
                     f"{pr[:, 1].mean():.3f}, corr {np.corrcoef(pr[:, 0], pr[:, 1])[0, 1]:.2f}" if hit > 2 else
                     f"reproduction: {hit} of {len(T)} matched; our baskets in that window: {cnt}")

    pd.set_option("display.width", 280)
    yr = main_d.groupby(main_d.t.dt.year).agg(baskets=("R", "size"), R=("R", "mean"), total=("R", "sum"),
                                              win=("R", lambda x: (x > 0).mean()), E2=("ne", lambda x: (x == 2).mean()),
                                              usd=("usd", "sum"))
    cols = ["trend", "k", "e1", "E2", "baskets", "per_day", "E2 share", "win%", "R/basket", "R/trade", "usd/basket",
            "total_R", "dSharpe", "days+%", "top10%", "worst basket", "worst day", "worst month", "loss streak", "maxDD",
            "recover days", "buy%", "R buy", "R sell"]
    g24 = G[G.window == "2024-26"]
    mr = g24[(g24.k == 0.5) & (g24.e1 == 0.25) & (g24.E2 == "E1+E2") & (g24.trend == "no filter")]["R/basket"].iat[0]
    me = g24[(g24.k == 0.5) & (g24.e1 == 0.25) & (g24.E2 == "E1 only") & (g24.trend == "no filter")]["R/basket"].iat[0]
    txt = "\n".join(lines + ["", "MAIN by year:", yr.round(3).to_string(), "", "GRID 2024-01..2026-11:",
                             g24[cols].round(3).to_string(index=False), "", "GRID 2016-26:",
                             G[G.window == "2016-26"][cols].round(3).to_string(index=False), "",
                             "RANDOM minutes 2024-26 (20 draws): mean / best",
                             Rn.groupby("set")[["R/basket", "win%", "dSharpe", "worst month"]].agg(["mean", "max"]).round(3).to_string(),
                             f"real main {mr:.4f}: share of random >= real {(Rn[Rn.set == 'main']['R/basket'] >= mr).mean():.2f}; "
                             f"real E1-only {me:.4f}: share {(Rn[Rn.set == 'e1only']['R/basket'] >= me).mean():.2f}"])
    (REPORTS / "pullback_trader.txt").write_text(txt, encoding="utf-8")
    print(txt)
    log_run("PULLBACK_TRADER", "ok", plan=sha[:12])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
