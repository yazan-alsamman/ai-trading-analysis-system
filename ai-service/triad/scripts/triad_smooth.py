"""TRIAD-SMOOTH (research_v3/experiments/registered/TRIAD-SMOOTH.md): smooth TRIAD's curve from the outside.
Levers: L1 open-risk cap, L2 daily loss stop, L3 cluster limit, L4 vol targeting. Choice on DEV 2019-2024 (LEVELS+TREND),
check on 2025-04..12 and 2026 (all three brains). Research only.  usage: python scripts/triad_smooth.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import triad_swarm14 as TS  # noqa: E402
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import apply_v12, build_trades, walk_forward  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/TRIAD-SMOOTH_results.md"
PRI = {"LEVELS": 0, "TREND": 1, "SWARM": 2}
WIN = {"DEV 2019-24": ("2019-01-01", "2024-12-31"), "TEST-25": ("2025-04-01", "2025-12-31"), "TEST-26": ("2026-01-01", "2026-11-05")}
GRID = {"L1 open-risk cap U": (4, 6, 8), "L3 cluster N/60min": (2, 3, 5), "L2 daily loss stop X": (3, 5, 8), "L4 vol target L": (20, 60)}


def levels_all():
    f = P / "triad_smooth_levels.parquet"
    if f.exists():
        return pd.read_parquet(f)
    bars = load_bars("XAUUSD")
    t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
    p, _ = walk_forward(t, X)
    d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
    d = d[(d.entry_time >= "2019-01-01") & (d.entry_time < "2026-01-01")][["entry_idx", "exit_idx", "side", "r", "w", "entry_time"]]
    lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_idx", "exit_idx", "side", "r", "w", "entry_time"]]
    V = pd.concat([d, lb], ignore_index=True); V["entry_time"] = pd.to_datetime(V.entry_time, utc=True)
    V = pd.DataFrame({"brain": "LEVELS", "e": V.entry_idx, "x": V.exit_idx, "side": V.side, "r": V.r, "u": 1.0 * V.w, "t": V.entry_time})
    V.to_parquet(f)
    return V


def book():
    T = pd.concat([levels_all(), TS.trend(), TS.swarm(7, 0.25)], ignore_index=True).dropna(subset=["e", "x", "r"])
    T = T[(T.t >= "2019-01-01") & (T.t < "2026-11-06")]
    T["e"] = T.e.astype(int); T["x"] = T.x.astype(int)
    # trading day: NY time + 6 h (Sunday-evening entries belong to Monday, as in the stored TRIAD daily series)
    T["pri"] = T.brain.map(PRI); T["d"] = (T.t.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    return T.sort_values(["e", "pri"]).reset_index(drop=True)


def run(T, side_cap=30, U=None, N=None, X=None):
    keep = np.zeros(len(T), bool); open_ = []          # (x, units, side)
    recent = {}                                         # (brain, side) -> list of entry idx
    closed = {}                                         # day -> list of (x, pnl)
    maxrisk = 0.0
    for k, (e, x, s, u, r, b, d) in enumerate(zip(T.e.to_numpy(), T.x.to_numpy(), T.side.to_numpy(), T.u.to_numpy(),
                                                  T.r.to_numpy(), T.brain.to_numpy(), T.d.to_numpy())):
        open_ = [o for o in open_ if o[0] > e]
        if side_cap is not None and sum(1 for o in open_ if o[2] == s) >= side_cap:
            continue
        if U is not None and sum(o[1] for o in open_) + u > U + 1e-9:
            continue
        if N is not None:
            lst = [v for v in recent.get((b, s), []) if v > e - 60]
            recent[(b, s)] = lst
            if len(lst) >= N:
                continue
        if X is not None and sum(p for xx, p in closed.get(d, []) if xx <= e) <= -X:
            continue
        keep[k] = True; open_.append((x, u, s)); maxrisk = max(maxrisk, sum(o[1] for o in open_))
        if N is not None:
            recent.setdefault((b, s), []).append(e)
        closed.setdefault(d, []).append((x, r * u))
    return keep, maxrisk


def daily(T, keep, days):
    g = T[keep]
    return (g.r * g.u).groupby(g.d).sum().reindex(days, fill_value=0.0)


def voltarget(d, L):
    sd = d.rolling(L, min_periods=L // 2).std().shift(1)
    tgt = sd.rolling(250, min_periods=60).median()
    m = (tgt / sd).clip(0.5, 2.0).fillna(1.0)
    return d * m


def evaluate(T, days, cfg):
    keep, mr = run(T, side_cap=cfg.get("cap", 30), U=cfg.get("U"), N=cfg.get("N"), X=cfg.get("X"))
    d = daily(T, keep, days)
    if cfg.get("L"):
        d = voltarget(d, cfg["L"])
    return keep, d, mr


def stats(T, keep, d, lo, hi, mr):
    w = d[(d.index >= pd.Timestamp(lo).date()) & (d.index <= pd.Timestamp(hi).date())]
    g = T[keep & (T.d >= pd.Timestamp(lo).date()).to_numpy() & (T.d <= pd.Timestamp(hi).date()).to_numpy()]
    m = UB.metrics(w)
    return {"trades": len(g), "win %": (g.r > 0).mean() * 100, **m, "max open risk": mr}


def main():
    T = book()
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    days = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    keep, base, mr = evaluate(T, days, {})
    for w, (lo, hi) in list(WIN.items())[1:]:
        a = base[(base.index >= pd.Timestamp(lo).date()) & (base.index <= pd.Timestamp(hi).date())]
        t_ = tri.copy(); t_.index = days; t_ = t_.reindex(a.index)
        print("parity", w, "corr vs stored TRIAD daily", round(a.corr(t_), 3), "totR", round(a.sum(), 1), "stored", round(t_.sum(), 1), flush=True)
    lo, hi = WIN["DEV 2019-24"]
    bdev = stats(T, keep, base, lo, hi, mr)
    rows = [{"lever": "BASE (cap 30)", "value": "", **bdev}]
    chosen = {}
    key = {"L1 open-risk cap U": "U", "L3 cluster N/60min": "N", "L2 daily loss stop X": "X", "L4 vol target L": "L"}
    for lev, vals in GRID.items():
        best = None
        for v in vals:
            cfg = {key[lev]: v}
            if lev == "L1 open-risk cap U":
                cfg["cap"] = None
            k_, d_, m_ = evaluate(T, days, cfg)
            s = stats(T, k_, d_, lo, hi, m_)
            rows.append({"lever": lev, "value": v, **s})
            if s["totR"] >= 0.8 * bdev["totR"] and (best is None or s["Sharpe"] > best[1]):
                best = (v, s["Sharpe"])
        if best and best[1] > bdev["Sharpe"]:
            chosen[key[lev]] = best[0]
        print(lev, "best", best, flush=True)
    DEV = pd.DataFrame(rows)
    combo = dict(chosen)
    if "U" in combo:
        combo["cap"] = None
    print("COMBO", combo, flush=True)

    res, ver = [], []
    variants = {"BASE (cap 30)": {}, f"COMBO {chosen}": combo}
    for lev in GRID:                                   # info: each lever alone at its DEV choice
        k = key[lev]
        if k in chosen:
            c = {k: chosen[k]}
            if k == "U":
                c["cap"] = None
            variants[f"info {lev}={chosen[k]}"] = c
    out = {}
    for nm, cfg in variants.items():
        k_, d_, m_ = evaluate(T, days, cfg)
        for w, (lo, hi) in WIN.items():
            s = stats(T, k_, d_, lo, hi, m_); out[(nm, w)] = s
            res.append({"variant": nm, "window": w, **s})
    R = pd.DataFrame(res)
    cn = f"COMBO {chosen}"
    for w in ("TEST-25", "TEST-26"):
        b, c = out[("BASE (cap 30)", w)], out[(cn, w)]
        pm = lambda s: int(s["pos months"].split("/")[0])  # noqa: E731
        imp = sum([(c["top10 days % of R"] or 1e9) < (b["top10 days % of R"] or 1e9), pm(c) > pm(b),
                   c["longest DD days"] < b["longest DD days"], c["pos days %"] > b["pos days %"]])
        ver.append({"window": w, "a Sharpe up": c["Sharpe"] > b["Sharpe"], "b DD not deeper": c["maxDD"] >= b["maxDD"],
                    "c >=2 smoothness gains": imp >= 2, "d totR >= 70%": c["totR"] >= 0.7 * b["totR"]})
    V = pd.DataFrame(ver); ok = bool(V.drop(columns="window").all().all())
    md = ["# TRIAD-SMOOTH results\n", "Spec: research_v3/experiments/registered/TRIAD-SMOOTH.md\n",
          "## DEV 2019-2024 grid (LEVELS + TREND)\n", DEV.round(2).to_markdown(index=False), f"\nChosen: {chosen}\n",
          "## All windows\n", R.round(2).to_markdown(index=False), "\n## Registered decision\n", V.to_markdown(index=False),
          f"\n**COMBO: {'RECOMMENDED (needs user OK for a new TRIAD version)' if ok else 'NOT recommended'}**\n"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 320); pd.set_option("display.max_columns", 30)
    print(DEV.round(2).to_string(index=False)); print(R.round(2).to_string(index=False)); print(V.to_string(index=False)); print("RECOMMENDED" if ok else "NOT recommended")


if __name__ == "__main__":
    main()
