"""Pullback strategy, raw rules, no model (plan gold_ai/plans/PULLBACK_PLAN.md, frozen).

Impulse = running zigzag leg on completed M5 closes (start pivot S -> extreme E), in the H4 trend.
Entry 1 at the first M1 close at/beyond the 52% retrace (still above 82%); entry 2 (2x lot) at the first close
at/beyond 82% while entry 1 is open. Stop S -/+ 0.1 ATR_H1 shared. Exit: each entry its own 0.3R (or 0.5R) target,
or variant B (basket breakeven + t x R1 after entry 2). Forced close at the day's flat time.
Run: python -m gold_ai.experiments.pullback  -> reports/pullback*.csv/txt, datasets/pullback/*.parquet
"""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .cand_families2 import tf_bars, trend_sign
from .cand_lab import entries_ok, load
from .mp_setup import _zigzag

PLAN = PKG / "plans" / "PULLBACK_PLAN.md"
OUT = PKG / "datasets" / "pullback"
LS, TGTS, KS = (1.5, 2.0, 3.0), (0.3, 0.5), (0.5, 1.0)
MODES = {"E1 only": 0, "E1+E2 separate": 1, "E1+E2 basket B": 2}
MAIN = (2.0, 0.3, 1.0, "E1+E2 separate")
FOCUS = ("2024-01-01", "2026-12-31")


# ---------------------------------------------------------------- legs
def leg_arrays(b: pd.DataFrame, k: float) -> dict:
    """Per M1 minute, from the last M5 bar completed at or before it: up-leg (S, iS, E) and down-leg (S, iS, E)."""
    n = len(b)
    q = tf_bars(b, "5min")
    qm = q["m"].to_numpy()
    p1, i1, t1, p0, i0, ex, iex = _zigzag(q["c"].to_numpy(np.float64), b["atr"].to_numpy()[qm], k)
    i1m = np.where(i1 >= 0, qm[np.maximum(i1, 0)], -1)
    i0m = np.where(i0 >= 0, qm[np.maximum(i0, 0)], -1)
    up = t1 == -1                       # current leg up: S = p1 (low), E = running max
    dn = t1 == 1                        # current leg down: S = p1 (high), E = running min
    res = {}
    for side, cur, other in ((1, up, dn), (-1, dn, up)):
        S = np.where(cur, p1, np.where(other, p0, np.nan))
        iS = np.where(cur, i1m, np.where(other, i0m, -1))
        E = np.where(cur, ex, np.where(other, p1, np.nan))
        for name, v in (("S", S), ("iS", iS.astype(float)), ("E", E)):
            arr = np.full(n, np.nan)
            arr[qm] = v
            res[(side, name)] = pd.Series(arr).ffill().to_numpy()
    return res


@numba.njit(cache=True)
def _scan(c, atr, trend, ok, S_up, iS_up, E_up, S_dn, iS_dn, E_dn, L, use_trend):
    n = len(c)
    out_m = []
    out_s = []
    last_up, last_dn = -2.0, -2.0
    for m in range(n):
        if not ok[m]:
            continue
        a = atr[m]
        for s in (1, -1):
            if s == 1:
                S, iS, E, last = S_up[m], iS_up[m], E_up[m], last_up
            else:
                S, iS, E, last = S_dn[m], iS_dn[m], E_dn[m], last_dn
            if not (S == S) or not (E == E) or iS < 0 or iS == last:
                continue
            if use_trend and trend[m] != s:
                continue
            leg = s * (E - S)
            if not (leg >= L * a):
                continue
            l1 = E - s * 0.52 * leg
            l2 = E - s * 0.82 * leg
            if s * (c[m] - l1) <= 0 and s * (c[m] - l2) > 0:
                out_m.append(m)
                out_s.append(s)
                if s == 1:
                    last_up = iS
                else:
                    last_dn = iS
    return np.array(out_m, np.int64), np.array(out_s, np.int64)


def find_setups(b: pd.DataFrame, k: float, L: float, use_trend: bool, legs: dict | None = None,
                tr: np.ndarray | None = None, ok: np.ndarray | None = None) -> pd.DataFrame:
    legs = legs if legs is not None else leg_arrays(b, k)
    tr = tr if tr is not None else trend_sign(b, "4h")
    ok = ok if ok is not None else entries_ok(b, np.arange(len(b)))
    c, a = b["close"].to_numpy(np.float64), b["atr"].to_numpy(np.float64)
    ms, ss = _scan(c, a, np.nan_to_num(tr), ok, legs[(1, "S")], legs[(1, "iS")], legs[(1, "E")],
                   legs[(-1, "S")], legs[(-1, "iS")], legs[(-1, "E")], L, use_trend)
    S = np.where(ss > 0, legs[(1, "S")][ms], legs[(-1, "S")][ms])
    E = np.where(ss > 0, legs[(1, "E")][ms], legs[(-1, "E")][ms])
    leg = ss * (E - S)
    return pd.DataFrame({"m": ms, "side": ss, "S": S, "E": E, "leg_atr": leg / a[ms],
                         "stop": S - ss * 0.1 * a[ms], "lvl2": E - ss * 0.82 * leg})


# ---------------------------------------------------------------- baskets
@numba.njit(cache=True)
def _exit_check(i, jp, s, o, h, l, spr, stop, tgt):
    """Returns (hit, price, why) for an open position on bar i. why 0 stop, 1 target."""
    if s > 0:
        if i > jp and o[i] <= stop:
            return True, o[i], 0
        if l[i] <= stop:
            return True, stop, 0
        if i > jp and o[i] >= tgt:
            return True, o[i], 1
        if h[i] >= tgt:
            return True, tgt, 1
    else:
        ao, ah, al = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]
        if i > jp and ao >= stop:
            return True, ao, 0
        if ah >= stop:
            return True, stop, 0
        if i > jp and ao <= tgt:
            return True, ao, 1
        if al <= tgt:
            return True, tgt, 1
    return False, np.nan, -1


@numba.njit(cache=True)
def basket(o, h, l, c, spr, t, flat, ok, m1, s, stop, lvl2, tm, mode, comm):
    """mode 0 entry 1 only, 1 two entries separate targets, 2 variant B.
    Returns R_basket, r1, r2, n_entries, exit bar, why1, why2, f1, f2, x1, x2, j2."""
    n = len(o)
    j1 = m1 + 1
    f1 = o[j1] + spr[j1] if s > 0 else o[j1]
    R1 = s * (f1 - stop)
    nan = np.nan
    if not (R1 > 0):
        return nan, nan, nan, 0, -1, -1, -1, f1, nan, nan, nan, -1
    t1 = f1 + s * tm * R1
    end = flat[j1]
    open1, open2, trig2 = True, False, mode == 0
    j2 = -1
    f2, R2, t2 = nan, nan, nan
    x1, x2, w1, w2 = nan, nan, -1, -1
    last = -1
    for i in range(j1, n):
        if i > j1 and t[i] >= end:
            px = o[i] if s > 0 else o[i] + spr[i]
            if open1:
                x1, w1, open1 = px, 2, False
            if open2:
                x2, w2, open2 = px, 2, False
            last = i
            break
        if j2 == i:                                   # entry 2 fills at this open
            f2 = o[i] + spr[i] if s > 0 else o[i]
            R2 = s * (f2 - stop)
            if R2 > 0:
                open2 = True
                if mode == 2:
                    p = (f1 + 2 * f2) / 3 + s * tm * R1 / 3
                    t1, t2 = p, p
                else:
                    t2 = f2 + s * tm * R2
            else:
                j2 = -1
        if open1:
            hit, px, w = _exit_check(i, j1, s, o, h, l, spr, stop, t1)
            if hit:
                x1, w1, open1, last = px, w, False, i
        if open2:
            hit, px, w = _exit_check(i, j2, s, o, h, l, spr, stop, t2)
            if hit:
                x2, w2, open2, last = px, w, False, i
        if open1 and not trig2 and s * (c[i] - lvl2) <= 0 and ok[i]:
            trig2 = True
            j2 = i + 1
        if not open1 and not open2 and j2 != i + 1:
            break
    if open1 or open2:
        return nan, nan, nan, 0, -1, -1, -1, f1, f2, x1, x2, j2
    pnl1 = s * (x1 - f1) - comm
    r1 = pnl1 / R1
    if f2 == f2 and x2 == x2:
        pnl2 = s * (x2 - f2) - comm
        return (pnl1 + 2 * pnl2) / R1, r1, pnl2 / R2, 2, last, w1, w2, f1, f2, x1, x2, j2
    return r1, r1, nan, 1, last, w1, w2, f1, f2, x1, x2, -1


@numba.njit(cache=True)
def run_baskets(o, h, l, c, spr, t, flat, ok, ms, ss, stops, lvl2s, tm, mode, comm):
    n = len(ms)
    R = np.full(n, np.nan); r1 = np.full(n, np.nan); r2 = np.full(n, np.nan)
    ne = np.zeros(n, np.int64); xb = np.full(n, -1, np.int64)
    for q in range(n):
        res = basket(o, h, l, c, spr, t, flat, ok, ms[q], ss[q], stops[q], lvl2s[q], tm, mode, comm)
        R[q], r1[q], r2[q], ne[q], xb[q] = res[0], res[1], res[2], res[3], res[4]
    return R, r1, r2, ne, xb


# ---------------------------------------------------------------- stats
def stats(d: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    """d: one row per basket with columns R, r1, r2, ne, side, t (trading day)."""
    if not len(d):
        return {"baskets": 0}
    dr = d.groupby("t")["R"].sum().reindex(days, fill_value=0.0)
    traded = dr[d.groupby("t").size().reindex(days, fill_value=0) > 0]
    eq = dr.cumsum()
    dd = eq - eq.cummax()
    trough = dd.idxmin()
    peak = eq[:trough].idxmax() if dd.min() < 0 else trough
    rec = eq[trough:][eq[trough:] >= eq[peak]]
    rec_days = (rec.index[0] - peak).days if len(rec) else np.nan
    loss = (d.sort_values("t")["R"] <= 0).to_numpy()
    streak = cur = 0
    for x in loss:
        cur = cur + 1 if x else 0
        streak = max(streak, cur)
    mo = dr.groupby(dr.index.to_period("M")).sum()
    trades = np.r_[d["r1"].dropna().to_numpy(), d["r2"].dropna().to_numpy()]
    top = traded.sort_values(ascending=False).head(10).sum()
    return {"baskets": len(d), "per_day": len(d) / len(days), "E2 share": (d["ne"] == 2).mean(),
            "win%": 100 * (d["R"] > 0).mean(), "R/basket": d["R"].mean(), "R/trade": trades.mean(),
            "total_R": dr.sum(), "dSharpe": dr.mean() / dr.std() * np.sqrt(252) if dr.std() > 0 else np.nan,
            "days+%": 100 * (traded > 0).mean(), "top10%": 100 * top / dr.sum() if dr.sum() > 0 else np.nan,
            "worst basket": d["R"].min(), "worst day": dr.min(), "worst month": mo.min(), "loss streak": streak,
            "maxDD": dd.min(), "recover days": rec_days, "buy%": 100 * (d["side"] > 0).mean(),
            "R buy": d.loc[d["side"] > 0, "R"].mean(), "R sell": d.loc[d["side"] < 0, "R"].mean()}


def main() -> None:
    sha = verify(PLAN)
    log_run("PULLBACK", "started", plan=sha[:12])
    OUT.mkdir(parents=True, exist_ok=True)
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    ok = entries_ok(b, np.arange(len(b)))
    tr = trend_sign(b, "4h")
    tday = pd.to_datetime(b["tday"].to_numpy())
    alld = pd.DatetimeIndex(sorted(tday.unique()))
    atr = b["atr"].to_numpy()

    # cut test (setups before the cut must not change when later data is removed)
    cut = int(b.index.searchsorted(pd.Timestamp("2025-03-14 12:00", tz="UTC")))
    lines = []
    for k in KS:
        full = find_setups(b, k, 2.0, True, tr=tr, ok=ok)
        bc = b.iloc[:cut].copy()
        part = find_setups(bc, k, 2.0, True, tr=trend_sign(bc, "4h"), ok=entries_ok(bc, np.arange(len(bc))))
        lo = cut - 1440 * 60
        f = full[(full["m"] < cut - 2) & (full["m"] > lo)].reset_index(drop=True)
        p = part[(part["m"] < cut - 2) & (part["m"] > lo)].reset_index(drop=True)
        same = len(f) == len(p) and np.allclose(f.to_numpy(float), p.to_numpy(float), equal_nan=True)
        lines.append(f"cut test k={k}: {len(f)} setups in the 60 days before the cut, identical = {same}")
        print(lines[-1], flush=True)
        if not same:
            raise SystemExit("cut test failed")

    rows, store = [], {}
    legs = {k: leg_arrays(b, k) for k in KS}
    for k in KS:
        for L in LS:
            for use_tr in (True, False):
                st = find_setups(b, k, L, use_tr, legs=legs[k], tr=tr, ok=ok)
                for tm in TGTS:
                    for mname, mode in MODES.items():
                        R, r1, r2, ne, xb = run_baskets(o, h, l, c, spr, t, flat, ok, st["m"].to_numpy(),
                                                        st["side"].to_numpy(), st["stop"].to_numpy(),
                                                        st["lvl2"].to_numpy(), tm, mode, comm)
                        d = st.assign(R=R, r1=r1, r2=r2, ne=ne, xb=xb, t=tday[st["m"].to_numpy() + 1]).dropna(subset=["R"])
                        cfg = {"k": k, "L": L, "target": tm, "mode": mname, "trend": "H4 trend" if use_tr else "no filter"}
                        if (L, tm, k, mname) == MAIN:
                            store["trend" if use_tr else "notrend"] = d
                        if use_tr and (L, tm, k) == MAIN[:3] and mname == "E1 only":
                            store["e1only"] = d
                        for wn, (a_, z_) in {"2024-26": FOCUS, "2016-26": ("2016-01-01", "2026-12-31")}.items():
                            dd_ = alld[(alld >= a_) & (alld <= z_)]
                            q = d[(d["t"] >= a_) & (d["t"] <= z_)]
                            rows.append({**cfg, "window": wn, **stats(q, dd_)})
        print("k", k, "done", flush=True)
    G = pd.DataFrame(rows)
    G.to_csv(REPORTS / "pullback_grid.csv", index=False)
    for nm, d in store.items():
        d.to_parquet(OUT / f"{nm}.parquet")

    # random-minute control for the main config and E1-only
    rnd = []
    valid = np.flatnonzero(ok & (np.nan_to_num(tr) != 0) & np.isfinite(atr))
    vmonth = tday[valid + 1].to_period("M")
    by_month = pd.Series(valid).groupby(vmonth.to_numpy()).apply(np.asarray).to_dict()
    for nm, mode in (("main", MODES[MAIN[3]]), ("e1only", 0)):
        real = store["trend" if nm == "main" else "e1only"]
        dstop = real["side"] * (c[real["m"]] - real["stop"]) / atr[real["m"]]
        d2 = real["side"] * (c[real["m"]] - real["lvl2"]) / atr[real["m"]]
        rm = real["t"].dt.to_period("M").to_numpy()
        for k_ in range(20):
            g = np.random.default_rng(900 + k_)
            mm = np.array([g.choice(by_month[x]) for x in rm])
            ss = tr[mm].astype(np.int64)
            stops = c[mm] - ss * dstop.to_numpy() * atr[mm]
            l2 = c[mm] - ss * d2.to_numpy() * atr[mm]
            R, r1, r2, ne, xb = run_baskets(o, h, l, c, spr, t, flat, ok, mm, ss, stops, l2, MAIN[1], mode, comm)
            d = pd.DataFrame({"m": mm, "side": ss, "R": R, "r1": r1, "r2": r2, "ne": ne,
                              "t": tday[mm + 1]}).dropna(subset=["R"])
            q = d[d["t"] >= FOCUS[0]]
            rnd.append({"set": nm, "draw": k_, **stats(q, alld[alld >= FOCUS[0]])})
    Rn = pd.DataFrame(rnd)
    Rn.to_csv(REPORTS / "pullback_random.csv", index=False)

    # yearly for the main config
    pd.set_option("display.width", 280)
    main_d = store["trend"]
    yr = main_d.groupby(main_d["t"].dt.year).agg(baskets=("R", "size"), R=("R", "mean"), total=("R", "sum"),
                                                 win=("R", lambda x: (x > 0).mean()), E2=("ne", lambda x: (x == 2).mean()))
    cols = ["trend", "k", "L", "target", "mode", "baskets", "per_day", "E2 share", "win%", "R/basket", "R/trade",
            "total_R", "dSharpe", "days+%", "top10%", "worst basket", "worst day", "worst month", "loss streak",
            "maxDD", "recover days", "buy%", "R buy", "R sell"]
    f24 = G[G["window"] == "2024-26"]
    mr = f24[(f24["k"] == 1.0) & (f24["L"] == 2.0) & (f24["target"] == 0.3) & (f24["mode"] == MAIN[3]) & (f24["trend"] == "H4 trend")]
    me = f24[(f24["k"] == 1.0) & (f24["L"] == 2.0) & (f24["target"] == 0.3) & (f24["mode"] == "E1 only") & (f24["trend"] == "H4 trend")]
    txt = "\n".join(lines + ["", "MAIN by year (all baskets):", yr.round(3).to_string(), "",
                             "GRID 2024-01..2026-11:", f24[cols].round(3).to_string(index=False), "",
                             "RANDOM minutes, 2024-26 (20 draws): mean / best",
                             Rn.groupby("set")[["R/basket", "win%", "dSharpe", "worst month"]].agg(["mean", "max"]).round(3).to_string(),
                             f"real main: R/basket {mr['R/basket'].iat[0]:.4f} dSharpe {mr['dSharpe'].iat[0]:.3f}; "
                             f"share of random draws >= real: R {(Rn[Rn.set == 'main']['R/basket'] >= mr['R/basket'].iat[0]).mean():.2f}",
                             f"real E1-only: R/basket {me['R/basket'].iat[0]:.4f}; share of random >= real: "
                             f"{(Rn[Rn.set == 'e1only']['R/basket'] >= me['R/basket'].iat[0]).mean():.2f}"])
    (REPORTS / "pullback.txt").write_text(txt, encoding="utf-8")
    print(txt)
    log_run("PULLBACK", "ok", plan=sha[:12])


if __name__ == "__main__":
    main()
