"""Candidate lab (owner direction 2026-12-12): find raw entry candidates that are not losing BEFORE any filter or model.

Each family is a plain rule that returns entries: decision bar m (its close is the decision), side (+1 buy / -1 sell),
and optionally a structural stop price. Entry = next minute's open (buys pay the spread).

Every candidate is tested against the same small exit grid, so entry and exit are chosen together:
  stop:   ATR_H1 x 0.5 / 1 / 2 / 3 / 4 from the fill, or the family's structural stop (at least 0.5 ATR_H1)
  target: 1R, 2R, or none (time exit only)
  hold:   60 minutes, or until the day's forced exit (16:45 NY)
Costs as everywhere: bar spread + 2 pts, commission 7$/lot round trip. Stop first when both hit in a minute.
No model, no filter: this measures the raw pool.

Run: python -m gold_ai.experiments.cand_lab [FAMILY ...] -> gold_ai/datasets/cand_lab/<family>.parquet, reports/cand_lab.txt
"""
from __future__ import annotations

import sys
import time

import numba
import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..settings import REPORTS, costs
from .zones_build import DATASETS, KEY, wilder_atr_h1

OUT = DATASETS / "cand_lab"
PURPOSE = "CAND LAB: raw candidates + exits, through 2026-11-05 (owner approved 2026-12-11)"
STOPS = ("0.5", "1", "2", "3", "4", "struct")
TARGETS = (1.0, 2.0, 0.0, -1.0)    # 0 = no target, -1 = trail (breakeven at +1R, then 1R behind the best price)
HOLDS = (60, 0)                    # 0 = until forced exit
PERIODS = {"2016-19": ("2016-01", "2019-12"), "2020-23": ("2020-01", "2023-12"), "2024-25H1": ("2024-01", "2025-06"),
           "25H2-26": ("2025-07", "2026-11")}
FAMILIES: dict = {}


def family(name):
    def deco(f):
        FAMILIES[name] = f
        return f
    return deco


@numba.njit(cache=True)
def sim_one(o, h, l, spr, t, end_ns, j, side, stop, tgt):
    """Like zones_build.simulate, with an optional target (nan = none) and an end time (time exit at that bar's open)."""
    n = len(o)
    for i in range(j, n):
        if i > j and t[i] >= end_ns:
            return i, (o[i] if side > 0 else o[i] + spr[i]), 2
        if side > 0:
            if i > j and o[i] <= stop:
                return i, o[i], 0
            if l[i] <= stop:
                return i, stop, 0
            if tgt == tgt:
                if i > j and o[i] >= tgt:
                    return i, o[i], 1
                if h[i] >= tgt:
                    return i, tgt, 1
        else:
            ao, ah, al = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]
            if i > j and ao >= stop:
                return i, ao, 0
            if ah >= stop:
                return i, stop, 0
            if tgt == tgt:
                if i > j and ao <= tgt:
                    return i, ao, 1
                if al <= tgt:
                    return i, tgt, 1
    return -1, np.nan, -1


@numba.njit(cache=True)
def sim_trail(o, h, l, spr, t, end_ns, j, side, stop, risk, cost_px):
    """No target. After +1R (bid/ask aware) the stop moves to entry + costs, then trails 1R behind the best price.
    Stop and trail updates use only completed minutes (the update after minute i applies from minute i+1)."""
    n = len(o)
    fill = o[j] + spr[j] if side > 0 else o[j]
    best = fill
    armed = False
    for i in range(j, n):
        if i > j and t[i] >= end_ns:
            return i, (o[i] if side > 0 else o[i] + spr[i]), 2
        if side > 0:
            if i > j and o[i] <= stop:
                return i, o[i], 0
            if l[i] <= stop:
                return i, stop, 0
            best = max(best, h[i])
            if not armed and best - fill >= risk:
                armed = True
            if armed:
                stop = max(stop, fill + cost_px, best - risk)
        else:
            ao, ah, al = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]
            if i > j and ao >= stop:
                return i, ao, 0
            if ah >= stop:
                return i, stop, 0
            best = min(best, al)
            if not armed and fill - best >= risk:
                armed = True
            if armed:
                stop = min(stop, fill - cost_px, best + risk)
    return -1, np.nan, -1


@numba.njit(cache=True)
def sim_all(o, h, l, spr, t, flat, js, sides, risks, tgt_r, hold_ns, comm):
    n = len(js)
    r = np.full(n, np.nan)
    gross = np.full(n, np.nan)
    why = np.full(n, -1, np.int64)
    for q in range(n):
        j, s, rk = js[q], sides[q], risks[q]
        if not (rk > 0):
            continue
        fill = o[j] + spr[j] if s > 0 else o[j]
        stop = fill - s * rk
        tgt = fill + s * tgt_r * rk if tgt_r > 0 else np.nan
        end = flat[j]
        if hold_ns > 0 and t[j] + hold_ns < end:
            end = t[j] + hold_ns
        if tgt_r < 0:
            xi, px, w = sim_trail(o, h, l, spr, t, end, j, s, stop, rk, spr[j] + comm)
        else:
            xi, px, w = sim_one(o, h, l, spr, t, end, j, s, stop, tgt)
        if xi < 0:
            continue
        r[q] = (s * (px - fill) - comm) / rk
        mid_fill = o[j] + 0.5 * spr[j]
        mid_px = px + 0.5 * spr[xi] if s > 0 else px - 0.5 * spr[xi]
        gross[q] = s * (mid_px - mid_fill) / rk
        why[q] = w
    return r, gross, why


def load() -> pd.DataFrame:
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE))
    b["atr"] = wilder_atr_h1(b).reindex(b.index, method="ffill").to_numpy()
    return b


def entries_ok(b: pd.DataFrame, m: np.ndarray, allow_news: bool = False) -> np.ndarray:
    """Valid entry at bar m+1: contiguous minute, not banned/news, spread ok, >= 15 min before the forced exit."""
    c = costs()
    j = m + 1
    ok = j < len(b)
    j = np.where(ok, j, 0)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    ok &= (t[j] - t[np.where(ok, m, 0)]) == 60_000_000_000
    ok &= ~b["entry_ban"].to_numpy()[j] & (allow_news | ~b["news_block"].to_numpy()[j])
    ok &= b["spread_px"].to_numpy()[j] <= c["max_spread_pts"] * c["point"]
    ok &= t[j] < flat[j] - 15 * 60_000_000_000
    ok &= np.isfinite(b["atr"].to_numpy()[j])
    return ok


def evaluate(b: pd.DataFrame, cand: pd.DataFrame, allow_news: bool = False) -> pd.DataFrame:
    """cand: m, side, [stop_px]. Returns one row per candidate x exit."""
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    cand = cand[entries_ok(b, cand["m"].to_numpy(), allow_news)].reset_index(drop=True)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    js = (cand["m"].to_numpy() + 1).astype(np.int64)
    sides = cand["side"].to_numpy().astype(np.int64)
    atr = b["atr"].to_numpy()[cand["m"].to_numpy()]
    fill = np.where(sides > 0, o[js] + spr[js], o[js])
    base = pd.DataFrame({"m": cand["m"], "j": js, "side": sides, "tday": b["tday"].to_numpy()[js],
                         "ny_hour": b["ny_mod"].to_numpy()[js] // 60})
    out = []
    for st in STOPS:
        if st == "struct":
            if "stop_px" not in cand:
                continue
            risk = np.maximum(sides * (fill - cand["stop_px"].to_numpy()), 0.5 * atr)
        else:
            risk = float(st) * atr
        for tg in TARGETS:
            for hd in HOLDS:
                r, g, w = sim_all(o, h, l, spr, t, flat, js, sides, risk.astype(np.float64), tg,
                                  np.int64(hd * 60_000_000_000), comm)
                d = base.copy()
                if tg < 0 and hd:
                    continue
                d["exit"] = f"S{st}_{'TRAIL' if tg < 0 else f'T{tg:g}'}_H{hd or 'EOD'}"
                d["r"], d["gross"], d["why"] = r, g, w
                out.append(d.dropna(subset=["r"]))
    return pd.concat(out, ignore_index=True)


def summarize(name: str, ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.copy()
    ev["month"] = pd.to_datetime(ev["tday"]).dt.to_period("M")
    ndays = ev["tday"].nunique()
    rows = []
    for ex, g in ev.groupby("exit"):
        row = {"family": name, "exit": ex, "per_day": len(g) / max(ndays, 1), "gross": g["gross"].mean(),
               "R_all": g["r"].mean()}
        for pn, (a, z) in PERIODS.items():
            q = g[(g["month"] >= pd.Period(a, "M")) & (g["month"] <= pd.Period(z, "M"))]
            row[pn] = q["r"].mean()
        rows.append(row)
    return pd.DataFrame(rows)


def main(names: list[str]) -> None:
    from . import cand_families  # noqa: F401  (registers the families)
    from .cand_lab import FAMILIES as REG  # the package module's registry (this file may run as __main__)
    OUT.mkdir(parents=True, exist_ok=True)
    b = load()
    allsum = []
    for n in names or list(REG):
        t0 = time.time()
        cand = REG[n](b)
        ev = evaluate(b, cand)
        ev.to_parquet(OUT / f"{n}.parquet")
        s = summarize(n, ev)
        allsum.append(s)
        best = s.sort_values("R_all", ascending=False).head(3)
        print(f"{n}: {len(cand)} raw, {s['per_day'].max():.2f}/day, {time.time() - t0:.0f}s | best "
              + "; ".join(f"{r.exit} {r.R_all:+.3f}" for r in best.itertuples()), flush=True)
    S = pd.concat(allsum, ignore_index=True)
    old = REPORTS / "cand_lab_summary.csv"
    if old.exists() and names:
        prev = pd.read_csv(old)
        S = pd.concat([prev[~prev["family"].isin(S["family"].unique())], S], ignore_index=True)
    S.to_csv(old, index=False)
    (REPORTS / "cand_lab.txt").write_text(S.round(3).to_string(), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
