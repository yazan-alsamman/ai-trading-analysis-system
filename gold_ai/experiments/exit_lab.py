"""Exit lab v2 (owner, 2026-12-12): dynamic stop and target per trade, chosen per family on recent data.

Candidates: the three pools (POOL16 + DIP8 + X6), ~70 a day. Entry = next minute's open (as in cand_lab).
Everything a rule uses is known at the close of the decision minute m.

STOP (distance from the fill, then kept inside a band):
  struct  = beyond the extreme of the last 30 minutes against the trade, + 0.1 ATR_H1
  atr075  = 0.75 ATR_H1        atr125 = 1.25 ATR_H1
  band: at least max(0.5 ATR_H1, cost / 0.07)  (cost <= 7% of the risk), at most 1.5 ATR_H1. No trade is dropped.
TARGET (distance from the fill):
  room    = what is still left of a normal day: median daily range of the past 20 days - today's range so far
  level   = nearest real level in the trade's direction at least 1R away (today's high/low so far, yesterday's
            high/low, the next two $50 levels, the day's VWAP), capped at `room`, at least 1R
  room50  = half of `room`, at least 1R
  fix15   = 1.5R
  partial = half closed at the `level` target, the other half: stop to entry + costs, trail 1R behind the best price
  none    = no target (comparison only)
All trades are closed at the forced end of the day at the latest.
Also recorded: MFE = the best price reached before the exit, in R (to measure the profit given back).
"""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..settings import REPORTS, costs
from .cand_lab import entries_ok, load
from .cand_pool import DIP8, POOL16, X6, load_dip, load_named, load_pool
from .range_build import day_vwap
from .zones_build import DATASETS

OUT = DATASETS / "exit_lab"
STOPS = ("struct", "atr075", "atr125")
TARGETS = ("level", "room50", "fix15", "partial", "none")
COST_SHARE = 0.07


@numba.njit(cache=True)
def sim_dyn(o, h, l, spr, t, flat, js, sides, risks, tdist, partial, comm):
    n = len(js)
    r = np.full(n, np.nan)
    why = np.full(n, -1, np.int64)
    mfe = np.full(n, np.nan)
    xout = np.full(n, -1, np.int64)
    for q in range(n):
        j, s, rk, td = js[q], sides[q], risks[q], tdist[q]
        fill = o[j] + spr[j] if s > 0 else o[j]
        stop = fill - s * rk
        tgt = fill + s * td if td == td else np.nan
        end = flat[j]
        best = fill
        half_px = np.nan          # price where the first half was closed (partial mode)
        armed = False
        xi, px, w = -1, np.nan, -1
        for i in range(j, len(o)):
            if i > j and t[i] >= end:
                xi, px, w = i, (o[i] if s > 0 else o[i] + spr[i]), 2
                break
            if s > 0:
                po, ph, pl = o[i], h[i], l[i]
            else:
                po, ph, pl = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]
            # stop first (conservative)
            if s > 0:
                if i > j and po <= stop:
                    xi, px, w = i, po, 0
                    break
                if pl <= stop:
                    xi, px, w = i, stop, 0
                    break
            else:
                if i > j and po >= stop:
                    xi, px, w = i, po, 0
                    break
                if ph >= stop:
                    xi, px, w = i, stop, 0
                    break
            if tgt == tgt and half_px != half_px:
                hit = False
                hp = tgt
                if s > 0:
                    if i > j and po >= tgt:
                        hit, hp = True, po
                    elif ph >= tgt:
                        hit = True
                else:
                    if i > j and po <= tgt:
                        hit, hp = True, po
                    elif pl <= tgt:
                        hit = True
                if hit:
                    if partial == 0:
                        best = hp if s * (hp - best) > 0 else best
                        xi, px, w = i, hp, 1
                        break
                    half_px = hp
                    armed = True
            best = max(best, ph) if s > 0 else min(best, pl)
            if armed:   # second half of a partial: entry + costs, then 1R behind the best (from the next minute)
                if s > 0:
                    stop = max(stop, fill + spr[j] + comm, best - rk)
                else:
                    stop = min(stop, fill - spr[j] - comm, best + rk)
        if xi < 0:
            continue
        if half_px == half_px:
            r[q] = (0.5 * s * (half_px - fill) + 0.5 * s * (px - fill) - comm) / rk
            why[q] = 3 if w != 1 else 1
        else:
            r[q] = (s * (px - fill) - comm) / rk
            why[q] = w
        mfe[q] = s * (best - fill) / rk
        xout[q] = xi
    return r, why, mfe, xout


def candidates() -> pd.DataFrame:
    parts = [load_pool().assign(pool="POOL16"), load_dip().assign(pool="DIP8"), load_named(X6).assign(pool="X6")]
    c = pd.concat(parts, ignore_index=True)[["m", "side", "family", "pool"]]
    return c.sort_values("m").drop_duplicates(["m", "side"]).reset_index(drop=True)


def context(b: pd.DataFrame) -> dict[str, np.ndarray]:
    """Per-minute values known at the close of that minute."""
    g = b.groupby("tday")
    dhi, dlo = g["high"].cummax().to_numpy(), g["low"].cummin().to_numpy()
    day = b.groupby("tday").agg(hi=("high", "max"), lo=("low", "min"))
    td = b["tday"].to_numpy()
    med20 = (day["hi"] - day["lo"]).rolling(20, min_periods=10).median().shift(1).reindex(td).to_numpy()
    lo30 = b["low"].rolling(30, min_periods=1).min().to_numpy()
    hi30 = b["high"].rolling(30, min_periods=1).max().to_numpy()
    return {"dhi": dhi, "dlo": dlo, "pdh": day["hi"].shift(1).reindex(td).to_numpy(),
            "pdl": day["lo"].shift(1).reindex(td).to_numpy(), "room": np.maximum(med20 - (dhi - dlo), 0.0),
            "vwap": day_vwap(b), "lo30": lo30, "hi30": hi30}


def stops_targets(b, cand, ctx, comm):
    m = cand["m"].to_numpy()
    j = m + 1
    s = cand["side"].to_numpy()
    o, spr, a = b["open"].to_numpy(), b["spread_px"].to_numpy(), b["atr"].to_numpy()[m]
    fill = np.where(s > 0, o[j] + spr[j], o[j])
    cost = spr[j] + comm
    lo_b, hi_b = np.maximum(0.5 * a, cost / COST_SHARE), 1.5 * a
    raw = {"struct": np.where(s > 0, fill - (ctx["lo30"][m] - 0.1 * a), (ctx["hi30"][m] + 0.1 * a) - fill),
           "atr075": 0.75 * a, "atr125": 1.25 * a}
    risks = {k: np.clip(np.where(v > 0, v, 0.0), lo_b, np.maximum(hi_b, lo_b)) for k, v in raw.items()}
    # candidate levels in the trade's direction (distance from the fill; <= 0 = behind us)
    r50_up = np.ceil(fill / 50.0) * 50.0
    r50_dn = np.floor(fill / 50.0) * 50.0
    lv = np.stack([np.where(s > 0, ctx["dhi"][m] - fill, fill - ctx["dlo"][m]),
                   np.where(s > 0, ctx["pdh"][m] - fill, fill - ctx["pdl"][m]),
                   np.where(s > 0, r50_up - fill, fill - r50_dn),
                   np.where(s > 0, r50_up + 50 - fill, fill - (r50_dn - 50)),
                   np.where(s > 0, ctx["vwap"][m] - fill, fill - ctx["vwap"][m])], axis=1)
    room = ctx["room"][m]
    tg = {}
    for k, rk in risks.items():
        d = np.where(lv >= rk[:, None], lv, np.inf).min(axis=1)        # nearest level at least 1R away
        d = np.where(np.isfinite(d), d, rk * 3)
        lvl = np.maximum(rk, np.minimum(d, room))
        tg[k] = {"level": lvl, "room50": np.maximum(rk, 0.5 * room), "fix15": 1.5 * rk, "partial": lvl,
                 "none": np.full(len(rk), np.nan)}
    return risks, tg


def run() -> pd.DataFrame:
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    cand = candidates()
    cand = cand[entries_ok(b, cand["m"].to_numpy())].reset_index(drop=True)
    ctx = context(b)
    risks, tg = stops_targets(b, cand, ctx, comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    js = (cand["m"].to_numpy() + 1).astype(np.int64)
    sides = cand["side"].to_numpy().astype(np.int64)
    base = cand.assign(j=js, tday=b["tday"].to_numpy()[js], ny_hour=b["ny_mod"].to_numpy()[js] // 60,
                       atr=b["atr"].to_numpy()[cand["m"].to_numpy()], fill=b["open"].to_numpy()[js])
    out = []
    for st in STOPS:
        for tt in TARGETS:
            r, w, mfe, _ = sim_dyn(o, h, l, spr, t, flat, js, sides, risks[st].astype(np.float64),
                                tg[st][tt].astype(np.float64), 1 if tt == "partial" else 0, comm)
            d = base.copy()
            d["stop"], d["target"] = st, tt
            d["risk"], d["tdist"] = risks[st], tg[st][tt]
            d["r"], d["why"], d["mfe"] = r, w, mfe
            out.append(d.dropna(subset=["r"]))
            print(st, tt, "done", flush=True)
    ev = pd.concat(out, ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    ev.to_parquet(OUT / "exits_all.parquet")
    return ev


if __name__ == "__main__":
    run()
