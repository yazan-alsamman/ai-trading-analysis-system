"""Entry families for the candidate lab. Each returns DataFrame(m, side[, stop_px]); m = decision bar (its close).
All use only bars up to and including m. Times are New York minutes of day (ny_mod), day = NY trading day (tday).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import family
from .range_build import day_vwap
from .zones_build import DATASETS


def dedup(c: pd.DataFrame, b: pd.DataFrame, gap_min: int = 30) -> pd.DataFrame:
    """Per side, drop a candidate within gap_min minutes of the previous kept one."""
    c = c.sort_values("m").reset_index(drop=True)
    t = b.index.as_unit("ns").asi8[c["m"].to_numpy()]
    keep = np.zeros(len(c), bool)
    last = {1: -np.inf, -1: -np.inf}
    for i, s in enumerate(c["side"].to_numpy()):
        if t[i] - last[s] >= gap_min * 60e9:
            keep[i] = True
            last[s] = t[i]
    return c[keep].reset_index(drop=True)


@family("random")
def random_entries(b: pd.DataFrame) -> pd.DataFrame:
    """Baseline: one random minute in every hour, random side."""
    rng = np.random.default_rng(0)
    hour = b.index.floor("1h").as_unit("ns").asi8
    starts = np.flatnonzero(np.r_[True, hour[1:] != hour[:-1]])
    ends = np.r_[starts[1:], len(b)]
    m = starts + (rng.random(len(starts)) * (ends - starts)).astype(int)
    return pd.DataFrame({"m": m, "side": rng.choice([-1, 1], len(m))})


@family("zones_v2")
def zones_v2(b: pd.DataFrame) -> pd.DataFrame:
    t = pd.read_parquet(DATASETS / "zones_v2" / "trades.parquet")
    return pd.DataFrame({"m": t["m"], "side": t["side"], "stop_px": t["stop"]})


def range_break(b: pd.DataFrame, r0: int, r1: int, until: int, wrap: bool = False) -> pd.DataFrame:
    """Range of [r0, r1) NY minutes of the day; first M1 close beyond it in [r1, until) -> trade the break.
    Structural stop: the other side of the range. One per side per day."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    in_r = ((mod >= r0) | (mod < r1)) if wrap else ((mod >= r0) & (mod < r1))
    rng = b[in_r].groupby("tday").agg(hi=("high", "max"), lo=("low", "min"))
    hi = rng["hi"].reindex(td).to_numpy()
    lo = rng["lo"].reindex(td).to_numpy()
    c = b["close"].to_numpy()
    win = (mod >= r1) & (mod < until)
    out = []
    for side, cond, stop in ((1, win & (c > hi), lo), (-1, win & (c < lo), hi)):
        idx = np.flatnonzero(cond)
        first = pd.Series(idx).groupby(td[idx]).first().to_numpy()
        out.append(pd.DataFrame({"m": first, "side": side, "stop_px": stop[first]}))
    return pd.concat(out, ignore_index=True)


@family("orb_london")
def orb_london(b):
    return range_break(b, 180, 210, 480)          # 03:00-03:30 NY range, break until 08:00


@family("orb_ny")
def orb_ny(b):
    return range_break(b, 570, 600, 720)          # 09:30-10:00 NY range, break until 12:00


@family("asia_break")
def asia_break(b):
    return range_break(b, 1080, 180, 660, wrap=True)   # Asia 18:00-03:00 range, break 03:00-11:00


@family("pd_sweep")
def pd_sweep(b: pd.DataFrame) -> pd.DataFrame:
    """Price goes past the previous day's high (low), then within 15 minutes closes back inside -> fade it.
    Stop beyond the sweep extreme. One per side per day."""
    td = b["tday"].to_numpy()
    day = b.groupby("tday").agg(hi=("high", "max"), lo=("low", "min"))
    pdh = day["hi"].shift(1).reindex(td).to_numpy()
    pdl = day["lo"].shift(1).reindex(td).to_numpy()
    h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
    out = []
    for side, past, lvl, ext in ((-1, h > pdh, pdh, h), (1, l < pdl, pdl, l)):
        idx = np.flatnonzero(past)
        first = pd.Series(idx).groupby(td[idx]).first().to_numpy()
        for k in first:
            for m in range(k, min(k + 16, len(c))):
                if td[m] != td[k]:
                    break
                if (side < 0 and c[m] < lvl[k]) or (side > 0 and c[m] > lvl[k]):
                    seg = ext[k:m + 1]
                    out.append((m, side, seg.max() if side < 0 else seg.min()))
                    break
    return pd.DataFrame(out, columns=["m", "side", "stop_px"])


def m15_bars(b: pd.DataFrame) -> pd.DataFrame:
    """Completed UTC 15-minute bars, with the position of their last minute (the decision bar)."""
    g = b.index.floor("15min")
    pos = pd.Series(np.arange(len(b)), index=b.index)
    q = pd.DataFrame({"o": b["open"].groupby(g).first(), "h": b["high"].groupby(g).max(),
                      "l": b["low"].groupby(g).min(), "c": b["close"].groupby(g).last(),
                      "m": pos.groupby(g).max(), "n": pos.groupby(g).size()})
    q = q[q["n"] == 15]
    rng = q["h"] - q["l"]
    q["avg"] = rng.rolling(96, min_periods=20).mean().shift(1)
    q["rng"] = rng
    q["posn"] = (q["c"] - q["l"]) / rng.where(rng > 0)
    return q


def big_m15(b, follow: bool) -> pd.DataFrame:
    q = m15_bars(b)
    big = q["rng"] > 2.0 * q["avg"]
    up = big & (q["posn"] >= 0.75)
    dn = big & (q["posn"] <= 0.25)
    out = []
    for cond, dirn in ((up, 1), (dn, -1)):
        s = dirn if follow else -dirn
        x = q[cond]
        stop = (x["l"] if s > 0 else x["h"]).to_numpy()
        out.append(pd.DataFrame({"m": x["m"].to_numpy(), "side": s, "stop_px": stop}))
    return pd.concat(out, ignore_index=True)


@family("m15_impulse_follow")
def m15_follow(b):
    return big_m15(b, True)


@family("m15_impulse_fade")
def m15_fade(b):
    return big_m15(b, False)


@family("vwap_pullback")
def vwap_pullback(b: pd.DataFrame) -> pd.DataFrame:
    """Price stayed on one side of the day's VWAP for the last 60 minutes, then dips to it and closes back on
    the same side -> trade with that side. Stop 0.1 ATR beyond the dip."""
    vw = day_vwap(b)
    c, h, l = (b[x].to_numpy() for x in ("close", "high", "low"))
    a = b["atr"].to_numpy()
    dev = pd.Series(c - vw)
    above = dev.rolling(60, min_periods=60).min().shift(1).to_numpy() > 0
    below = dev.rolling(60, min_periods=60).max().shift(1).to_numpy() < 0
    warm = b.groupby("tday").cumcount().to_numpy() >= 90
    buy = np.flatnonzero(warm & above & (l <= vw) & (c > vw))
    sell = np.flatnonzero(warm & below & (h >= vw) & (c < vw))
    c1 = pd.DataFrame({"m": buy, "side": 1, "stop_px": l[buy] - 0.1 * a[buy]})
    c2 = pd.DataFrame({"m": sell, "side": -1, "stop_px": h[sell] + 0.1 * a[sell]})
    return dedup(pd.concat([c1, c2]), b, 60)


# ---- from the owner's earlier project (ai-trading-analysis-system, the "LVL engine" catalog, 2026-12-12) ----

def level_break(b: pd.DataFrame, levels: dict[str, np.ndarray], start: int = 120, end: int = 960) -> pd.DataFrame:
    """Each level (one value per bar, constant within the day) traded once a day, on its first touch between
    start and end (NY minutes): price comes from below and trades up through it -> buy; from above -> sell.
    Decision at the touching minute's close, entry next open (a stop order would fill at the level; this is worse)."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
    pc = np.r_[np.nan, c[:-1]]
    win = (mod >= start) & (mod < end)
    out = []
    for name, lv in levels.items():
        up = win & (pc < lv) & (h >= lv)
        dn = win & (pc > lv) & (l <= lv)
        touch = up | dn
        idx = np.flatnonzero(touch)
        first = pd.Series(idx).groupby(td[idx]).first().to_numpy()
        out.append(pd.DataFrame({"m": first, "side": np.where(up[first], 1, -1), "level": name}))
    return pd.concat(out, ignore_index=True)


def day_levels(b: pd.DataFrame) -> dict[str, np.ndarray]:
    td = b["tday"].to_numpy()
    mod = b["ny_mod"].to_numpy()
    day = b.groupby("tday").agg(hi=("high", "max"), lo=("low", "min"), cl=("close", "last"))
    prev = day.shift(1)
    d5 = day.rolling(5).agg({"hi": "max", "lo": "min"}).shift(1)
    wk = day.index - pd.to_timedelta(day.index.dayofweek, unit="D")
    w = day.groupby(wk).agg(hi=("hi", "max"), lo=("lo", "min")).shift(1).reindex(wk)
    w.index = day.index
    asia = b[(mod >= 1140) | (mod < 120)].groupby("tday").agg(hi=("high", "max"), lo=("low", "min")).reindex(day.index)
    P = (prev.hi + prev.lo + prev.cl) / 3
    r = lambda s: s.reindex(td).to_numpy()  # noqa: E731
    return {"PDH": r(prev.hi), "PDL": r(prev.lo), "D5H": r(d5.hi), "D5L": r(d5.lo), "PWH": r(w.hi), "PWL": r(w.lo),
            "ASH": r(asia.hi), "ASL": r(asia.lo), "R50U": r(np.ceil(prev.cl / 50) * 50),
            "R50D": r(np.floor(prev.cl / 50) * 50), "PR1": r(2 * P - prev.lo), "PS1": r(2 * P - prev.hi)}


def _lv(keys):
    def f(b):
        L = day_levels(b)
        return level_break(b, {k: L[k] for k in keys})
    return f


for _name, _keys in {"lvl_pd": ("PDH", "PDL"), "lvl_d5": ("D5H", "D5L"), "lvl_pw": ("PWH", "PWL"),
                     "lvl_asia": ("ASH", "ASL"), "lvl_r50": ("R50U", "R50D"), "lvl_pivot": ("PR1", "PS1")}.items():
    family(_name)(_lv(_keys))


@family("tsmom")
def tsmom(b: pd.DataFrame) -> pd.DataFrame:
    """At fixed NY times (03:00 London open, 08:00, 09:30 NY open, 13:00): the return since the same minute
    yesterday, in units of its 60-day standard deviation; |z| >= 0.5 -> trade with its sign."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    c = b["close"].to_numpy()
    out = []
    for T in (180, 480, 570, 780):
        idx = np.flatnonzero(mod == T - 1)          # the minute that closes at T
        s = pd.Series(c[idx], index=td[idx])
        s = s[~s.index.duplicated()]
        ret = s.diff()
        z = ret / ret.rolling(60, min_periods=30).std().shift(1)
        pos = pd.Series(idx, index=td[idx])
        pos = pos[~pos.index.duplicated()]
        ok = z.abs() >= 0.5
        out.append(pd.DataFrame({"m": pos[ok].to_numpy(), "side": np.sign(z[ok]).astype(int).to_numpy()}))
    return pd.concat(out, ignore_index=True)


def round_all(b: pd.DataFrame, step: float, off: float = 0.0, start: int = 0, end: int = 1440,
              retouch_atr: float | None = None) -> pd.DataFrame:
    """Every multiple of `step` (+off) that price crosses: up-cross -> buy, down-cross -> sell.
    Once per level per day; with retouch_atr, again after price has moved that many ATR_H1 away from the level."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
    a = b["atr"].to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    lu = np.floor((pc - off) / step) * step + step + off
    ld = np.ceil((pc - off) / step) * step - step + off
    win = (mod >= start) & (mod < end) if start < end else ((mod >= start) | (mod < end))
    up = win & (h >= lu)
    dn = win & (l <= ld) & ~up
    idx = np.flatnonzero(up | dn)
    lev = np.where(up[idx], lu[idx], ld[idx])
    out, seen = [], {}
    far = {}
    for i, L in zip(idx, lev):
        key = (td[i], round(L, 4))
        if key in seen:
            if retouch_atr is None or not far.get(key, False):
                continue
        seen[key] = i
        far[key] = False
        out.append((i, 1 if up[i] else -1))
    if retouch_atr is not None:
        # mark levels as "far" once price has moved retouch_atr * ATR away after their last touch (causal scan)
        out, seen, far = [], {}, {}
        lvls_today: dict = {}
        cur_day = None
        for i in range(1, len(c)):
            if td[i] != cur_day:
                cur_day, lvls_today = td[i], {}
            for L, st in lvls_today.items():
                if not st[1] and abs(c[i] - L) >= retouch_atr * a[i]:
                    lvls_today[L] = (st[0], True)
            if not win[i] or not (up[i] or dn[i]):
                continue
            L = round(lu[i] if up[i] else ld[i], 4)
            st = lvls_today.get(L)
            if st is None or st[1]:
                lvls_today[L] = (i, False)
                out.append((i, 1 if up[i] else -1))
    return pd.DataFrame(out, columns=["m", "side"])


def cross_levels(b: pd.DataFrame, levels: dict[str, np.ndarray], retouch_atr: float | None = 1.0,
                 shift_atr: float = 0.0) -> pd.DataFrame:
    """Generic level cross: price crosses a level (array per bar, NaN = not known yet) -> trade the cross direction.
    Once per level per day; again after price moved retouch_atr * ATR_H1 away from it. shift_atr moves every level
    by that many ATR_H1 (fixed at the day's first bar) - the placebo control."""
    td = b["tday"].to_numpy()
    h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
    a = b["atr"].to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    if shift_atr:
        a0 = pd.Series(a).groupby(td).transform("first").to_numpy()
    out = []
    for name, L in levels.items():
        L = L + shift_atr * a0 if shift_atr else L
        up = (pc < L) & (h >= L)
        dn = (pc > L) & (l <= L)
        idx = np.flatnonzero(up | dn)
        last_day, armed, last_lv = None, True, np.nan
        far_since = np.full(len(c), False)
        if retouch_atr is not None:
            far_since = np.abs(c - L) >= retouch_atr * a
        k_prev = -1
        for i in idx:
            if td[i] != last_day or L[i] != last_lv:
                last_day, armed, last_lv = td[i], True, L[i]
            elif not armed and retouch_atr is not None and far_since[k_prev + 1:i].any():
                armed = True
            if armed:
                out.append((i, 1 if up[i] else -1, name))
                armed, k_prev = False, i
    return pd.DataFrame(out, columns=["m", "side", "level"])


def more_levels(b: pd.DataFrame) -> dict[str, np.ndarray]:
    """Levels known in advance or fixed once set. Values are NaN until known."""
    td = b["tday"].to_numpy()
    mod = b["ny_mod"].to_numpy()
    o = b["open"].to_numpy()
    day = b.groupby("tday").agg(op=("open", "first"), hi=("high", "max"), lo=("low", "min"), cl=("close", "last"))
    r = lambda s: s.reindex(td).to_numpy()  # noqa: E731
    wk = day.index - pd.to_timedelta(day.index.dayofweek, unit="D")
    wopen = day.groupby(wk)["op"].transform("first")
    mkey = day.index.to_period("M")
    mopen = day.groupby(mkey)["op"].transform("first")
    mon = day.groupby(mkey).agg(hi=("hi", "max"), lo=("lo", "min"))
    pm = mon.shift(1).reindex(mkey)
    pm.index = day.index
    d20 = day[["hi", "lo"]].rolling(20).agg({"hi": "max", "lo": "min"}).shift(1)

    def session_open(minute):
        s = pd.Series(np.where(mod == minute, o, np.nan)).groupby(td).transform("max").to_numpy()
        return np.where(mod >= minute, s, np.nan) if minute < 1020 else s
    return {"DO": r(day["op"]), "WO": r(wopen), "MO": r(mopen), "PDC": r(day["cl"].shift(1)),
            "PMH": r(pm["hi"]), "PML": r(pm["lo"]), "D20H": r(d20["hi"]), "D20L": r(d20["lo"]),
            "LDO": session_open(180), "NYO": session_open(570),
            "PDH": r(day["hi"].shift(1)), "PDL": r(day["lo"].shift(1))}


def news_moves(b: pd.DataFrame, cat: str, after: int, min_z: float, follow: bool) -> pd.DataFrame:
    """USD release (category A or B, one per release time). Move = close `after` minutes after the release minus the
    close of the minute before it, in ATR_H1. |move| >= min_z -> trade with it (follow) or against it (fade).
    Evaluate with allow_news=True (these entries sit inside the normal news block)."""
    from ..data.calendar import news_events
    ev = news_events()
    t_rel = pd.DatetimeIndex(ev.loc[ev["cat"] == cat, "time"].drop_duplicates())
    t = b.index
    c = b["close"].to_numpy()
    a = b["atr"].to_numpy()
    i0 = t.searchsorted(t_rel - pd.Timedelta(minutes=1))
    i1 = t.searchsorted(t_rel + pd.Timedelta(minutes=after - 1))
    ok = (i1 < len(t)) & (i0 < len(t))
    i0, i1, tr = i0[ok], i1[ok], t_rel[ok]
    ok = (t[i0] == tr - pd.Timedelta(minutes=1)) & (t[i1] == tr + pd.Timedelta(minutes=after - 1))
    i0, i1 = i0[ok], i1[ok]
    z = (c[i1] - c[i0]) / a[i1]
    keep = np.abs(z) >= min_z
    side = np.sign(z[keep]).astype(int) * (1 if follow else -1)
    return pd.DataFrame({"m": i1[keep], "side": side})


def extreme_cross(b: pd.DataFrame, n_days: int) -> pd.DataFrame:
    """First cross of the previous n_days' high (buy) or low (sell) per day."""
    td = b["tday"].to_numpy()
    day = b.groupby("tday").agg(hi=("high", "max"), lo=("low", "min"))
    ext = day.rolling(n_days).agg({"hi": "max", "lo": "min"}).shift(1)
    L = {"H": ext["hi"].reindex(td).to_numpy(), "L": ext["lo"].reindex(td).to_numpy()}
    return cross_levels(b, L, retouch_atr=None)


def tv_surge(b: pd.DataFrame, follow: bool, vol_x: float = 5.0, rng_x: float = 3.0) -> pd.DataFrame:
    """A minute with tick volume >= vol_x and range >= rng_x times their 60-minute medians (past only):
    trade with its close direction (follow) or against it (fade). At most one per 30 minutes per side."""
    tv = b["tick_volume"].astype(float)
    rg = b["high"] - b["low"]
    tv_m = tv.rolling(60, min_periods=30).median().shift(1)
    rg_m = rg.rolling(60, min_periods=30).median().shift(1)
    d = np.sign(b["close"] - b["open"]).to_numpy()
    hit = ((tv >= vol_x * tv_m) & (rg >= rng_x * rg_m)).to_numpy() & (d != 0)
    m = np.flatnonzero(hit)
    c = pd.DataFrame({"m": m, "side": (d[m] * (1 if follow else -1)).astype(int)})
    return dedup(c, b, 30)
