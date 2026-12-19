"""Universal Event Engine — event families (docs/ENGINE_DESIGN.md §2.1).

Every family is a function ctx → DataFrame with columns
    i         M1 bar position where the event is KNOWN (at that bar's close)
    side      natural direction proposed by the event (+1 buy / −1 sell)
    family    family name
    type      event type inside the family
    strength  normalised size of the event (ATR units or a ratio), larger = stronger
    ref       reference price of the event where one exists (the level broken / swept), else NaN
All families are causal: changing or removing bars after bar i never changes an event at bar i
(tests/test_engine_events.py). Events on higher timeframes (M5, daily, weekly) use completed bars only.
De-duplication across minutes (cool-downs) is NOT done here; it belongs to decision points (points.py).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .. import smc
from ..indicators import atr as m1_atr
from ..ict import session_sweeps
from ..levels import build_levels, htf_atr
from ..setups import level_events

MIN_MINS, MAX_MINS = 30, 22 * 60          # eligible: 30 → 1320 minutes after the 18:00 NY reopen
COLS = ["i", "side", "family", "type", "strength", "ref"]
FAMILIES: dict[str, Callable[["Ctx"], pd.DataFrame]] = {}


def family(name: str):
    def reg(fn):
        FAMILIES[name] = fn
        return fn
    return reg


class Ctx:
    """Shared, lazily computed inputs for all families on one bar buffer (UTC M1 bars)."""

    def __init__(self, bars: pd.DataFrame, cal: pd.DataFrame | None = None, round_step: float | str = 25.0):
        self.bars = bars
        self.cal = cal
        self.lv = build_levels(bars, round_step=round_step)
        self.mins = self.lv["mins"].to_numpy()
        self.day = self.lv["day"].to_numpy()
        self.week = self.lv["week"].to_numpy()
        self.o, self.h, self.l, self.c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
        self.atr_h1 = htf_atr(bars, "1h", 24).to_numpy()
        self.atr_m1 = m1_atr(bars, 14).to_numpy()
        self.N = len(bars)
        self._tf5 = None

    @property
    def tf5(self) -> tuple[pd.DataFrame, np.ndarray]:
        """Completed M5 bars and, for each, the M1 position of its last minute."""
        if self._tf5 is None:
            tf = smc.resample(self.bars, "5min")
            tf = tf[tf.close_time <= self.bars.index[-1] + pd.Timedelta(minutes=1)]   # drop the forming bar
            last = self.bars.index.searchsorted(pd.DatetimeIndex(tf.close_time), side="left") - 1
            self._tf5 = (tf, last)
        return self._tf5


def _frame(i, side, fam, typ, strength, ref=np.nan) -> pd.DataFrame:
    i = np.asarray(i, dtype=np.int64)
    n = len(i)
    side = np.nan_to_num(np.asarray(side, dtype="float64")).astype(np.int64)   # NaN direction → 0 (dropped later)
    return pd.DataFrame({"i": i, "side": np.broadcast_to(side, n).copy(),
                         "family": fam, "type": np.broadcast_to(np.asarray(typ, dtype=object), n).copy(),
                         "strength": np.broadcast_to(np.asarray(strength, dtype="float64"), n).copy(),
                         "ref": np.broadcast_to(np.asarray(ref, dtype="float64"), n).copy()})


def _rising(mask: np.ndarray) -> np.ndarray:
    return np.flatnonzero(mask & ~np.r_[False, mask[:-1]])


def _same_minute_ratio(ctx: Ctx, x: np.ndarray, lookback: int = 20) -> np.ndarray:
    """x ÷ median of x at the same NY minute-of-day over the previous `lookback` trading days."""
    g = pd.DataFrame({"d": ctx.day, "m": ctx.mins, "v": x}).pivot_table(index="d", columns="m", values="v")
    b = g.rolling(lookback, min_periods=max(5, lookback // 2)).median().shift(1).stack().rename("b")
    base = pd.DataFrame({"d": ctx.day, "m": ctx.mins}).join(b, on=["d", "m"])["b"].to_numpy()
    return x / base


# ----------------------------------------------------------------------------------------------------- LEVEL
@family("LEVEL")
def level(ctx: Ctx) -> pd.DataFrame:
    """v1.2 events: first break / touch per (day, level, value, kind). Break → with the break; touch → rejection."""
    ev = level_events(ctx.bars, ctx.lv)
    side = ev.kind.map({"break_up": 1, "break_down": -1, "touch_from_below": -1, "touch_from_above": 1}).to_numpy()
    i = ev.i.to_numpy()
    typ = ev.group + "_" + np.where(ev.kind.str.startswith("break"), "break", "touch")
    strength = side * (ctx.c[i] - ev.level.to_numpy()) / ctx.atr_h1[i]
    return _frame(i, side, "LEVEL", typ.to_numpy(), strength, ev.level.to_numpy())


# -------------------------------------------------------------------------------------------------- COMPRESS
@family("COMPRESS")
def compress(ctx: Ctx) -> pd.DataFrame:
    """First close beyond the prior day's (week's) range after NR7 / NR4-week / ATR5÷ATR20 ≤ 0.75 (one per period)."""
    b, c, day, week = ctx.bars, ctx.c, ctx.day, ctx.week
    g = b.groupby(day)
    D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
    D["rng"] = D.h - D.l
    pc = D.c.shift()
    tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
    D["nr7"] = D.rng == D.rng.rolling(7).min()
    D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
    D["rng20"] = D.rng.rolling(20).mean()
    P = D.shift(1)                                   # completed days only
    gw = b.groupby(week)
    W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
    W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
    PW = W.shift(1)                                  # completed weeks only
    ok = (ctx.mins >= MIN_MINS) & (ctx.mins < MAX_MINS)
    out = []
    for typ, hi, lo, flag, grp in (
            ("NR7", P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy(), P.nr7.reindex(day).to_numpy(), day),
            ("NR4W", PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(), PW.nr4.reindex(week).to_numpy(), week),
            ("VOLC", P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy(), P.volc.reindex(day).to_numpy(), day)):
        act = ok & (flag == True)  # noqa: E712  (NaN → False)
        up, dn = act & (c > hi), act & (c < lo)
        e = pd.DataFrame({"i": np.r_[np.flatnonzero(up), np.flatnonzero(dn)],
                          "side": np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]})
        e["g"] = grp[e.i.to_numpy()]
        e = e.sort_values("i").drop_duplicates("g")
        i, s = e.i.to_numpy(), e.side.to_numpy()
        lvl = np.where(s > 0, hi[i], lo[i])
        out.append(_frame(i, s, "COMPRESS", typ, s * (c[i] - lvl) / ctx.atr_h1[i], lvl))
    return pd.concat(out, ignore_index=True)


# --------------------------------------------------------------------------------------------------- IMPULSE
@family("IMPULSE")
def impulse(ctx: Ctx) -> pd.DataFrame:
    c, o = ctx.c, ctx.o
    out = []
    body = c - o
    r = np.abs(body) / ctx.atr_m1
    i = _rising(r >= 3.0)
    out.append(_frame(i, np.sign(body[i]), "IMPULSE", "M1_BODY", r[i]))
    tf, last = ctx.tf5
    b5 = (tf.close - tf.open).to_numpy()
    r5 = np.abs(b5) / tf.atr.to_numpy()
    t = np.flatnonzero(r5 >= 2.0)
    out.append(_frame(last[t], np.sign(b5[t]), "IMPULSE", "M5_BODY", r5[t]))
    for typ, n, k in (("MOVE15", 15, 1.0), ("MOVE60", 60, 1.5)):
        mv = (c - np.r_[np.full(n, np.nan), c[:-n]]) / ctx.atr_h1
        for sd in (1, -1):
            i = _rising(sd * mv >= k)
            out.append(_frame(i, sd, "IMPULSE", typ, np.abs(mv[i])))
    e = pd.concat(out, ignore_index=True)
    return e[e.side != 0]


# ----------------------------------------------------------------------------------------------------- SWEEP
@family("SWEEP")
def sweep(ctx: Ctx) -> pd.DataFrame:
    tf, last = ctx.tf5
    out = []
    for typ, ev in (("SWING", smc.sweep_events(tf, 2, reclaim=0)),
                    ("EQUAL", smc.sweep_events(tf, 2, 0, 0.1, 1.0, 0.15))):
        if len(ev):
            t = ev.t.to_numpy()
            out.append(_frame(last[t], ev.side.to_numpy(), "SWEEP", typ, ev.pen_atr.to_numpy(), ev.level.to_numpy()))
    ss = session_sweeps(tf, ctx.lv, ctx.bars.index)
    if len(ss):
        t = ss.t.to_numpy()
        pen = np.abs(ss.extreme.to_numpy() - ss.level.to_numpy()) / tf.atr.to_numpy()[t]
        out.append(_frame(last[t], ss.side.to_numpy(), "SWEEP", "SESSION_" + ss.col.str.upper().to_numpy(), pen,
                          ss.level.to_numpy()))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=COLS)


# ------------------------------------------------------------------------------------------------- STRUCTURE
@family("STRUCTURE")
def structure(ctx: Ctx) -> pd.DataFrame:
    tf, last = ctx.tf5
    ev = smc.structure_events(tf, 2, mode="close")
    if not len(ev):
        return pd.DataFrame(columns=COLS)
    t = ev.t.to_numpy()
    s = ev.side.to_numpy()
    strength = s * (tf.close.to_numpy()[t] - ev.level.to_numpy()) / tf.atr.to_numpy()[t]
    return _frame(last[t], s, "STRUCTURE", ev.kind.to_numpy(), strength, ev.level.to_numpy())


# ------------------------------------------------------------------------------------------------------ FLOW
@family("FLOW")
def flow(ctx: Ctx) -> pd.DataFrame:
    c, o = ctx.c, ctx.o
    A = ctx.atr_h1
    upc = pd.Series((c > o).astype(float)).rolling(60).sum().to_numpy()
    dnc = pd.Series((c < o).astype(float)).rolling(60).sum().to_numpy()
    net = (c - np.r_[np.full(60, np.nan), c[:-60]]) / A
    out = []
    bv = _rising((upc >= 34) & (net <= -0.5))            # most candles up, net move down → votes say UP
    bw = _rising((dnc >= 34) & (net >= 0.5))
    out.append(_frame(bv, 1, "FLOW", "VOTES", np.abs(net[bv])))
    out.append(_frame(bw, -1, "FLOW", "VOTES", np.abs(net[bw])))
    # TICKVOL_SURGE was removed in E0 (before any outcome was computed): the broker's tick counting changed over the
    # years (p99 ÷ median tick volume ≈ 7–9× in 2018–19 vs ≈ 1.7× in 2024–26; a 3× surge rule fired 1.8–17.7 times a
    # day by year, an adaptive one 4.9–17.5), so a "surge" would mostly encode the data regime / the year.
    return pd.concat(out, ignore_index=True)


# --------------------------------------------------------------------------------------------------- SESSION
@family("SESSION")
def session(ctx: Ctx) -> pd.DataFrame:
    idx, c, o = ctx.bars.index, ctx.c, ctx.o
    out = []
    for typ, tz, (hh, mm) in (("LDN_OPEN15", "Europe/London", (8, 0)), ("NY_OPEN15", "America/New_York", (9, 30))):
        loc = idx.tz_convert(tz)
        start = np.flatnonzero((loc.hour == hh) & (loc.minute == mm))
        end_t = idx[start] + pd.Timedelta(minutes=14)
        j = idx.searchsorted(end_t)
        ok = (j < len(idx))
        start, j = start[ok], j[ok]
        ok = idx[j] == end_t[ok]                    # the 15th minute exists
        start, j = start[ok], j[ok]
        mv = (c[j] - o[start]) / ctx.atr_h1[j]
        nz = mv != 0
        out.append(_frame(j[nz], np.sign(mv[nz]), "SESSION", typ, np.abs(mv[nz])))
    if ctx.cal is not None:
        ev = ctx.cal[(ctx.cal.currency == "USD") & (ctx.cal.importance >= 3)]
        t = pd.DatetimeIndex(ev.ts.dt.tz_convert("UTC")).unique().floor("min")
        j = idx.searchsorted(t)
        ok = j < len(idx)
        t, j = t[ok], j[ok]
        ok = idx[j] == t                             # bar of the release minute exists
        j = j[ok]
        mv = (c[j] - o[j]) / ctx.atr_h1[j]
        nz = mv != 0
        out.append(_frame(j[nz], np.sign(mv[nz]), "SESSION", "NEWS_1M", np.abs(mv[nz])))
    return pd.concat(out, ignore_index=True)


# --------------------------------------------------------------------------------------------------- CONTROL
@family("CONTROL")
def control(ctx: Ctx) -> pd.DataFrame:
    """Placebo: minutes picked by a hash of the timestamp (≈ 1 in 90), random side. Same in backtest and live."""
    z = (ctx.bars.index.as_unit("s").asi8 // 60).astype(np.uint64)      # minutes since epoch
    with np.errstate(over="ignore"):                  # splitmix64: wrap-around multiplication is intended
        z = z + np.uint64(0x9E3779B97F4A7C15)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        z = z ^ (z >> np.uint64(31))
    i = np.flatnonzero(z % np.uint64(90) == 0)
    side = np.where((z[i] >> np.uint64(40)) & np.uint64(1), 1, -1)
    return _frame(i, side, "CONTROL", "RANDOM", np.zeros(len(i)))


# ------------------------------------------------------------------------------------------------------- all
def all_events(ctx: Ctx, families: list[str] | None = None) -> pd.DataFrame:
    """Every family's events in the eligible window, with a finite H1 ATR, sorted by bar."""
    parts = []
    for name in families or list(FAMILIES):
        e = FAMILIES[name](ctx)
        if len(e):
            parts.append(e[COLS])
    ev = pd.concat(parts, ignore_index=True)
    i = ev.i.to_numpy()
    ok = (i >= 0) & (ctx.mins[i] >= MIN_MINS) & (ctx.mins[i] < MAX_MINS) & np.isfinite(ctx.atr_h1[i]) \
        & np.isfinite(ev.strength.to_numpy()) & np.isin(ev.side.to_numpy(), (-1, 1))
    ev = ev[ok].astype({"i": np.int64, "side": np.int64, "strength": "float64", "ref": "float64",
                        "family": str, "type": str})
    return ev.sort_values(["i", "family", "type", "side", "strength"], kind="stable").reset_index(drop=True)
