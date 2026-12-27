"""Opportunity generator (primary layer of the meta-labeling system) -- prototype.

Every function `gen_*` takes a Ctx and returns candidate rows in the shared
interface (see DESIGN.md):

    t, pos, setup, side, entry_kind, entry_price, sl, tp, max_bars, atr_ref, ev_*

Causality
- A decision is taken at the CLOSE of M1 bar `pos` (higher timeframes: the last
  M1 bar inside the HTF bar, column `pos` of engine.data.higher_tf). Entry is
  at the open of bar pos+1 (market). `t` = time of bar pos (bar open time, as in
  the M1 index; the bar closes one minute later).
- Every quantity used at `pos` is built from bars <= pos: levels of a period
  are published only after the period ends, fractals only after their right
  wing closed, HTF indicators are forward-filled from completed HTF bars.

Provisional geometry (only to compare setups; the real one is another
component): market entry, SL = 1.0 x ATR14(M15), TP = 1.0 x SL, 180 bars.
`sl`/`tp` here are distances anchored on the reference price (close of bar pos
for shorts, close + spread for longs); the labeler re-anchors them on the
actual fill so R is exact (see "Interface changes" in DESIGN.md).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(_ROOT, "research"))
os.chdir(_ROOT)                      # engine data paths are relative to the project root
from engine.config import Costs, NEWS_B_WINDOW, NEWS_WINDOWS, PERIODS, SERVER_TZ  # noqa: E402
from engine.data import atr, load_market, news_events  # noqa: E402

M5_COOLDOWN = 60          # minutes between two events of the same (setup, level, side)
GRID = 5.0                # round-number grid ($); class = largest of 100/50/25/10/5 dividing the level
SESSIONS = {              # server minutes [start, end) of the ranges whose H/L become levels
    "asia": (60, 540),    # 01:00-09:00 (until Frankfurt)
    "lon": (600, 930),    # 10:00-15:30 (London open until US data)
    "ny": (930, 1380),    # 15:30-23:00 -> published the next day
}


# ----------------------------------------------------------------------------- context
def _resample(m: pd.DataFrame, rule: str) -> pd.DataFrame:
    pos = pd.Series(np.arange(len(m)), index=m.index)
    r = m.resample(rule, label="left", closed="left")
    f = pd.DataFrame({"open": r["open"].first(), "high": r["high"].max(), "low": r["low"].min(),
                      "close": r["close"].last(), "vol": r["tick_volume"].sum(),
                      "pos": pos.resample(rule, label="left", closed="left").last()}).dropna(subset=["close"])
    f["pos"] = f["pos"].astype(int)
    return f


def _ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def _rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


@dataclass
class Ctx:
    m: pd.DataFrame                      # M1 bars (engine.load_market) with extra columns
    tf: dict = field(default_factory=dict)  # "M5","M15","H1","H4" frames

    @property
    def n(self) -> int:
        return len(self.m)

    def to_m1(self, pos: np.ndarray, vals: np.ndarray) -> np.ndarray:
        """Forward-fill values published at M1 positions `pos` (HTF bar closes)."""
        out = np.full(self.n, np.nan)
        out[pos] = vals
        return pd.Series(out).ffill().to_numpy()


def build_ctx(start=None, end=None) -> Ctx:
    end = end if end is not None else PERIODS["DEV"][1]
    if end >= PERIODS["HOLDOUT"][0]:
        raise ValueError("HOLDOUT is locked")
    m = load_market(Costs(), start=start, end=end)
    ctx = Ctx(m=m)
    for name, rule in (("M5", "5min"), ("M15", "15min"), ("H1", "1h"), ("H4", "4h")):
        f = _resample(m, rule)
        f["atr14"] = atr(f, 14).to_numpy()
        f["ema20"] = _ema(f["close"].to_numpy(), 20)
        f["ema50"] = _ema(f["close"].to_numpy(), 50)
        ctx.tf[name] = f
    m15 = ctx.tf["M15"]
    m["atr15"] = ctx.to_m1(m15["pos"].to_numpy(), m15["atr14"].to_numpy())
    for name in ("M5", "M15", "H1", "H4"):
        ctx.tf[name]["a"] = m["atr15"].to_numpy()[ctx.tf[name]["pos"].to_numpy()]
    return ctx


# ----------------------------------------------------------------------------- helpers
def _rows(ctx: Ctx, pos, side, setup, **ev) -> pd.DataFrame:
    pos = np.asarray(pos, dtype=np.int64)
    side = np.broadcast_to(np.asarray(side, dtype=np.int8), pos.shape).copy()
    a = ctx.m["atr15"].to_numpy()[pos]
    df = pd.DataFrame({"t": ctx.m.index.to_numpy()[pos], "pos": pos, "setup": setup, "side": side,
                       "entry_kind": "market", "entry_price": np.nan,
                       "sl": a * 1.0, "tp": a * 1.0, "max_bars": 180, "atr_ref": a})
    for k, v in ev.items():
        df[f"ev_{k}"] = np.broadcast_to(np.asarray(v), pos.shape) if np.ndim(v) == 0 else np.asarray(v)
    df = df[np.isfinite(df["atr_ref"]) & (df["atr_ref"] > 0) & (df["side"] != 0)]
    return df


def cooldown(df: pd.DataFrame, keys: list[str], minutes: int = M5_COOLDOWN) -> pd.DataFrame:
    """Keep an event only if no event of the same key group was KEPT in the previous `minutes`."""
    if df.empty:
        return df
    df = df.sort_values(keys + ["t"]).reset_index(drop=True)
    t = df["t"].to_numpy().astype("datetime64[m]").astype(np.int64)
    g = df.groupby(keys, sort=False).ngroup().to_numpy()
    keep = np.zeros(len(df), bool)
    last_g, last_t = -1, -10**12
    for i in range(len(df)):
        if g[i] != last_g:
            last_g, last_t = g[i], -10**12
        if t[i] - last_t >= minutes:
            keep[i] = True
            last_t = t[i]
    return df[keep].sort_values("t").reset_index(drop=True)


def _day_id(idx: pd.DatetimeIndex) -> np.ndarray:
    return idx.normalize().to_numpy()


def _shifted_group_level(m: pd.DataFrame, key: np.ndarray, col: str, how: str) -> np.ndarray:
    """Value of the PREVIOUS group's high max / low min, broadcast to each bar."""
    s = m[col].groupby(key)
    v = s.max() if how == "max" else s.min()
    return v.shift(1).reindex(key).to_numpy()


def level_arrays(ctx: Ctx) -> dict[str, np.ndarray]:
    """Per M1 bar, price of each named level as known at that bar's close (NaN if unknown)."""
    m = ctx.m
    idx = m.index
    day = _day_id(idx)
    week = (idx.normalize() - pd.to_timedelta(idx.dayofweek, unit="D")).to_numpy()
    month = idx.to_period("M").to_timestamp().to_numpy()
    mod = m["mod"].to_numpy()
    L = {
        "pdh": _shifted_group_level(m, day, "high", "max"), "pdl": _shifted_group_level(m, day, "low", "min"),
        "pwh": _shifted_group_level(m, week, "high", "max"), "pwl": _shifted_group_level(m, week, "low", "min"),
        "pmh": _shifted_group_level(m, month, "high", "max"), "pml": _shifted_group_level(m, month, "low", "min"),
        "do": m["open"].groupby(day).transform("first").to_numpy(),
        "wo": m["open"].groupby(week).transform("first").to_numpy(),
    }
    for s, (a, b) in SESSIONS.items():
        inside = (mod >= a) & (mod < b)
        hi = m["high"].where(inside).groupby(day).transform("max").to_numpy()
        lo = m["low"].where(inside).groupby(day).transform("min").to_numpy()
        if s == "ny":   # previous day's NY session
            dh = pd.Series(m["high"].where(inside).groupby(day).max())
            dl = pd.Series(m["low"].where(inside).groupby(day).min())
            L["pnyh"], L["pnyl"] = dh.shift(1).reindex(day).to_numpy(), dl.shift(1).reindex(day).to_numpy()
        else:
            pub = mod >= b
            L[f"{s}h"], L[f"{s}l"] = np.where(pub, hi, np.nan), np.where(pub, lo, np.nan)
    return L


def fractals(f: pd.DataFrame, n: int):
    """Swing highs/lows confirmed n bars later. Returns per-HTF-bar arrays of the
    last and previous confirmed swing high/low and the HTF index where each was made."""
    h, lo = f["high"], f["low"]
    N = len(f)
    w = 2 * n + 1
    sh = ((h == h.rolling(w, center=True).max()) & (h.shift(1).rolling(n).max() < h)).to_numpy()
    sl = ((lo == lo.rolling(w, center=True).min()) & (lo.shift(1).rolling(n).min() > lo)).to_numpy()
    h, lo = h.to_numpy(), lo.to_numpy()
    out = {}
    for name, flag, val in (("sh", sh, h), ("sl", sl, lo)):
        conf = np.flatnonzero(flag) + n                 # confirmation bar
        last = np.full(N, np.nan)
        prev = np.full(N, np.nan)
        made = np.full(N, np.nan)
        pmade = np.full(N, np.nan)
        src = np.flatnonzero(flag)
        last[conf] = val[src]
        prev[conf[1:]] = val[src[:-1]]
        made[conf] = src
        pmade[conf[1:]] = src[:-1]
        out[name] = pd.Series(last).ffill().to_numpy()
        out[name + "_prev"] = pd.Series(prev).ffill().to_numpy()
        out[name + "_made"] = pd.Series(made).ffill().to_numpy()
        out[name + "_pmade"] = pd.Series(pmade).ffill().to_numpy()
        out[name + "_conf"] = conf
    return out


# ----------------------------------------------------------------------------- level engine (M5)
def level_events(ctx: Ctx, name: str, L_up: np.ndarray, L_dn: np.ndarray, family: str,
                 grid: bool = False, extra: dict | None = None, keep=None) -> pd.DataFrame:
    """Generic interaction of M5 closes with a level.

    L_up / L_dn: M5-aligned level above / below the previous close (equal for a single level).
    Events (a = ATR14 M15, c/h/l M5 bar, cp previous M5 close):
      break   cp < L <= c (or mirror)                                  side = direction of the cross
      failed  a break whose opposite cross of the same level happened <= 6 M5 bars earlier
      reject  approach from below, h in [L-0.15a, L+0.10a], c < L, previous bar h < L-0.15a   side away
      sweep   approach from below, h > L+0.10a, c < L                                         side away
      retest  reject/sweep from the side a break of the same level went to, <= 24 bars after it;
              side = direction of that break
    """
    f = ctx.tf["M5"]
    o, h, lo, c, a = (f[k].to_numpy() for k in ("open", "high", "low", "close", "a"))
    pos = f["pos"].to_numpy()
    cp = np.r_[np.nan, c[:-1]]
    hp = np.r_[np.nan, h[:-1]]
    lp = np.r_[np.nan, lo[:-1]]
    kk = np.arange(len(f))
    recs = []
    with np.errstate(invalid="ignore"):
        # crosses
        up = (cp < L_up) & (c >= L_up)
        dn = (cp > L_dn) & (c <= L_dn)
        recs.append(pd.DataFrame({"k": kk[up], "L": L_up[up], "kind": "cross", "dir": 1}))
        recs.append(pd.DataFrame({"k": kk[dn], "L": L_dn[dn], "kind": "cross", "dir": -1}))
        # touches from below (resistance) / above (support)
        tb = (cp < L_up) & (c < L_up) & (h >= L_up - 0.15 * a) & (hp < L_up - 0.15 * a)
        rej_b = tb & (h <= L_up + 0.10 * a)
        swp_b = (cp < L_up) & (c < L_up) & (h > L_up + 0.10 * a)
        ta = (cp > L_dn) & (c > L_dn) & (lo <= L_dn + 0.15 * a) & (lp > L_dn + 0.15 * a)
        rej_a = ta & (lo >= L_dn - 0.10 * a)
        swp_a = (cp > L_dn) & (c > L_dn) & (lo < L_dn - 0.10 * a)
    for msk, Lv, kind, d in ((rej_b, L_up, "reject", -1), (swp_b, L_up, "sweep", -1),
                             (rej_a, L_dn, "reject", 1), (swp_a, L_dn, "sweep", 1)):
        recs.append(pd.DataFrame({"k": kk[msk], "L": Lv[msk], "kind": kind, "dir": d}))
    e = pd.concat(recs, ignore_index=True)
    e = e[np.isfinite(e["L"])]
    if e.empty:
        return pd.DataFrame()
    # classify with the history of crosses of the same level value
    e["Lr"] = np.round(e["L"].to_numpy(), 2)
    e = e.sort_values(["Lr", "k", "kind"]).reset_index(drop=True)
    is_x = e["kind"].eq("cross")
    e["xk"] = np.where(is_x, e["k"], np.nan)
    e["xd"] = np.where(is_x, e["dir"], np.nan)
    g = e.groupby("Lr", sort=False)
    e["last_xk"] = g["xk"].shift(1)
    e["last_xd"] = g["xd"].shift(1)
    e[["last_xk", "last_xd"]] = e.groupby("Lr", sort=False)[["last_xk", "last_xd"]].ffill()
    age = e["k"] - e["last_xk"]
    setup = np.where(is_x, "break", e["kind"])
    setup = np.where(is_x & (e["last_xd"] == -e["dir"]) & (age <= 6), "failed", setup)
    retest = (~is_x) & (e["last_xd"] == e["dir"]) & (age <= 24)
    setup = np.where(retest, "retest", setup)
    e["ev"] = setup
    if keep is not None:
        e = e[e["ev"].isin(keep)]
    k = e["k"].to_numpy()
    side = e["dir"].to_numpy()
    Lv = e["L"].to_numpy()
    ev = dict(level=name, level_px=Lv, dist_atr=(c[k] - Lv) / a[k],
              pierce_atr=np.where(side < 0, h[k] - Lv, Lv - lo[k]) / a[k],
              body_atr=(c[k] - o[k]) / a[k], x_age=(e["k"] - e["last_xk"]).to_numpy())
    if grid:
        cls = np.full(len(Lv), 5)
        for step in (10, 25, 50, 100):
            cls = np.where(np.isclose(np.mod(Lv, step), 0) | np.isclose(np.mod(Lv, step), step), step, cls)
        ev["round_class"] = cls
    if extra:
        for key, arr in extra.items():
            ev[key] = arr[k]
    out = _rows(ctx, pos[k], side, np.char.add(f"{family}_", e["ev"].to_numpy().astype(str)), **ev)
    return cooldown(out, ["setup", "ev_level", "ev_level_px", "side"])


def _m5(ctx: Ctx, arr_m1: np.ndarray) -> np.ndarray:
    return arr_m1[ctx.tf["M5"]["pos"].to_numpy()]


# ----------------------------------------------------------------------------- families
def gen_key_levels(ctx: Ctx) -> pd.DataFrame:
    """Previous day/week/month H/L, day & week open, session H/L (Asia, London, prev NY)."""
    out = []
    for name, arr in level_arrays(ctx).items():
        La = _m5(ctx, arr)
        fam = {"pdh": "lvl_pd", "pdl": "lvl_pd", "pwh": "lvl_pw", "pwl": "lvl_pw", "pmh": "lvl_pm",
               "pml": "lvl_pm", "do": "lvl_open", "wo": "lvl_open"}.get(name, "lvl_sess")
        out.append(level_events(ctx, name, La, La, fam))
    return pd.concat(out, ignore_index=True)


def gen_round(ctx: Ctx) -> pd.DataFrame:
    c = ctx.tf["M5"]["close"].to_numpy()
    cp = np.r_[np.nan, c[:-1]]
    L_up = np.ceil(cp / GRID) * GRID
    L_dn = np.floor(cp / GRID) * GRID
    return level_events(ctx, "round", L_up, L_dn, "round", grid=True)


def _structure(fr) -> np.ndarray:
    up = (fr["sh"] > fr["sh_prev"]) & (fr["sl"] > fr["sl_prev"])
    dn = (fr["sh"] < fr["sh_prev"]) & (fr["sl"] < fr["sl_prev"])
    return np.where(up, 1, np.where(dn, -1, 0))


def gen_swings(ctx: Ctx) -> pd.DataFrame:
    """Fractal swing H/L on M5 (n=3), M15 (n=2), H1 (n=2) as levels.
    A break of a swing is BOS if it goes with the swing structure (HH+HL / LH+LL), CHoCH if against."""
    out = []
    for tfn, n in (("M5", 3), ("M15", 2), ("H1", 2)):
        f = ctx.tf[tfn]
        fr = fractals(f, n)
        st = ctx.to_m1(f["pos"].to_numpy(), _structure(fr).astype(float))
        for nm in ("sh", "sl"):
            La = _m5(ctx, ctx.to_m1(f["pos"].to_numpy(), fr[nm]))
            e = level_events(ctx, f"{tfn}_{nm}", La, La, f"swing{tfn}", extra={"struct": _m5(ctx, st)})
            if e.empty:
                continue
            brk = e["setup"].str.endswith("_break")
            bos = np.sign(e["ev_struct"]) == e["side"]
            choch = np.sign(e["ev_struct"]) == -e["side"]
            e.loc[brk & bos, "setup"] = f"swing{tfn}_bos"
            e.loc[brk & choch, "setup"] = f"swing{tfn}_choch"
            out.append(e)
    return pd.concat(out, ignore_index=True)


def gen_equal_hl(ctx: Ctx) -> pd.DataFrame:
    """Equal highs/lows (liquidity pools): the last two M15 swing highs (lows) within 0.10 ATR;
    level = the outer one, alive for 96 M15 bars after confirmation."""
    f = ctx.tf["M15"]
    fr = fractals(f, 2)
    a = f["a"].to_numpy()
    out = []
    for nm, outer in (("sh", np.maximum), ("sl", np.minimum)):
        last, prev = fr[nm], fr[nm + "_prev"]
        conf = fr[nm + "_conf"]
        conf = conf[conf < len(f)]
        lvl = np.full(len(f), np.nan)
        for k in conf:
            if np.isfinite(prev[k]) and abs(last[k] - prev[k]) <= 0.10 * a[k]:
                lvl[k:k + 96] = outer(last[k], prev[k])
        La = _m5(ctx, ctx.to_m1(f["pos"].to_numpy(), lvl))
        out.append(level_events(ctx, f"eq{nm[1]}", La, La, "eqhl", keep=("sweep", "break", "failed", "reject")))
    return pd.concat(out, ignore_index=True)


def gen_double(ctx: Ctx) -> pd.DataFrame:
    """Double top/bottom on M15 swings: two swing highs within 0.15 ATR, >= 4 bars apart, neck
    (lowest low between them) >= 0.5 ATR below; armed for 12 M15 bars after the 2nd swing is
    confirmed; first M5 close through the neck -> trade the break (short for a top)."""
    f = ctx.tf["M15"]
    fr = fractals(f, 2)
    a, hi, lo = f["a"].to_numpy(), f["high"].to_numpy(), f["low"].to_numpy()
    m5 = ctx.tf["M5"]
    m5pos, m5c = m5["pos"].to_numpy(), m5["close"].to_numpy()
    fpos = f["pos"].to_numpy()
    rows_pos, rows_side, rows_neck = [], [], []
    for nm, sgn in (("sh", -1), ("sl", 1)):
        for k in fr[nm + "_conf"]:
            if k >= len(f):
                continue
            p1, p2 = fr[nm + "_pmade"][k], fr[nm + "_made"][k]
            if not np.isfinite(p1):
                continue
            p1, p2 = int(p1), int(p2)
            v1, v2 = fr[nm + "_prev"][k], fr[nm][k]
            if p2 - p1 < 4 or abs(v1 - v2) > 0.15 * a[k]:
                continue
            if sgn < 0:
                neck = lo[p1:p2 + 1].min()
                if min(v1, v2) - neck < 0.5 * a[k]:
                    continue
                top = max(v1, v2)
            else:
                neck = hi[p1:p2 + 1].max()
                if neck - max(v1, v2) < 0.5 * a[k]:
                    continue
                top = min(v1, v2)
            end = fpos[min(k + 12, len(f) - 1)]
            j0 = np.searchsorted(m5pos, fpos[k], side="right")
            j1 = np.searchsorted(m5pos, end, side="right")
            seg = m5c[j0:j1]
            hit_neck = (seg < neck) if sgn < 0 else (seg > neck)
            hit_top = (seg > top) if sgn < 0 else (seg < top)
            if hit_neck.any():
                i = int(np.argmax(hit_neck))
                if hit_top[:i].any():
                    continue
                rows_pos.append(m5pos[j0 + i]); rows_side.append(sgn); rows_neck.append(neck)
    return _rows(ctx, rows_pos, rows_side, "double_neckbreak", level_px=np.array(rows_neck))


def gen_compression(ctx: Ctx) -> pd.DataFrame:
    out = []
    f = ctx.tf["M5"]
    h, lo, c, a, pos = (f[k].to_numpy() for k in ("high", "low", "close", "a", "pos"))
    cp = np.r_[np.nan, c[:-1]]
    for N in (12, 48):                                   # Donchian of the previous N M5 bars
        hh = pd.Series(h).rolling(N).max().shift(1).to_numpy()
        ll = pd.Series(lo).rolling(N).min().shift(1).to_numpy()
        w = (hh - ll) / a
        with np.errstate(invalid="ignore"):
            up = (c > hh) & (cp <= hh)
            dn = (c < ll) & (cp >= ll)
        for msk, s in ((up, 1), (dn, -1)):
            out.append(_rows(ctx, pos[msk], s, f"donchian{N}_break", width_atr=w[msk]))
    # NR7 on H1: high/low of an H1 bar that is the narrowest of the last 7 -> breakout levels for 4 H1 bars
    g = ctx.tf["H1"]
    rng = (g["high"] - g["low"]).to_numpy()
    nr7 = rng <= pd.Series(rng).rolling(7).min().to_numpy()
    for col, nm in (("high", "nr7h"), ("low", "nr7l")):
        lv = np.full(len(g), np.nan)
        for k in np.flatnonzero(nr7):
            lv[k:k + 5] = g[col].to_numpy()[k]
        La = _m5(ctx, ctx.to_m1(g["pos"].to_numpy(), lv))
        out.append(level_events(ctx, nm, La, La, "nr7H1", keep=("break",)))
    # Bollinger(20,2) inside Keltner(20, 1.5 ATR20) on M15 for >= 6 bars, then release
    q = ctx.tf["M15"]
    cq = q["close"]
    mid = cq.rolling(20).mean()
    sd = cq.rolling(20).std()
    kc = 1.5 * atr(q, 20)
    sq = ((mid + 2 * sd) < (mid + kc)).to_numpy()
    run = pd.Series(sq).groupby((~pd.Series(sq)).cumsum()).cumsum().to_numpy()
    rel = (~sq) & (np.r_[0, run[:-1]] >= 6)
    side = np.sign(cq.to_numpy() - mid.to_numpy())
    out.append(_rows(ctx, q["pos"].to_numpy()[rel], side[rel], "squeeze_release",
                     sq_bars=np.r_[0, run[:-1]][rel]))
    return pd.concat(out, ignore_index=True)


def _trend(ctx: Ctx, tfn: str) -> np.ndarray:
    """+1/-1/0 on the higher timeframe: EMA20 vs EMA50 and close vs EMA50 agree, published at HTF close."""
    f = ctx.tf[tfn]
    e20, e50, c = f["ema20"].to_numpy(), f["ema50"].to_numpy(), f["close"].to_numpy()
    tr = np.where((e20 > e50) & (c > e50), 1, np.where((e20 < e50) & (c < e50), -1, 0)).astype(float)
    return ctx.to_m1(f["pos"].to_numpy(), tr)


def gen_pullbacks(ctx: Ctx) -> pd.DataFrame:
    out = []
    # EMA20 touch on the entry TF while the next TF up trends; first touch after being away
    for etf, ttf in (("M5", "M15"), ("M15", "H1"), ("H1", "H4")):
        f = ctx.tf[etf]
        h, lo, c, e, a, pos = (f[k].to_numpy() for k in ("high", "low", "close", "ema20", "a", "pos"))
        tr = _trend(ctx, ttf)[pos]
        lp, hp, ep = np.r_[np.nan, lo[:-1]], np.r_[np.nan, h[:-1]], np.r_[np.nan, e[:-1]]
        with np.errstate(invalid="ignore"):
            lg = (tr > 0) & (lo <= e) & (c > e) & (lp > ep)
            sh = (tr < 0) & (h >= e) & (c < e) & (hp < ep)
        for msk, s in ((lg, 1), (sh, -1)):
            out.append(_rows(ctx, pos[msk], s, f"emapb_{etf}", depth_atr=((e - (lo if s > 0 else h)) * s / a)[msk]))
    # Keltner (EMA20 -/+ 1.0 ATR) deep pullback on M15 in H1 trend: wick through the band, close back inside
    f = ctx.tf["M15"]
    h, lo, c, e, a, pos = (f[k].to_numpy() for k in ("high", "low", "close", "ema20", "a", "pos"))
    tr = _trend(ctx, "H1")[pos]
    with np.errstate(invalid="ignore"):
        lg = (tr > 0) & (lo <= e - a) & (c > e - a)
        sh = (tr < 0) & (h >= e + a) & (c < e + a)
    for msk, s in ((lg, 1), (sh, -1)):
        out.append(_rows(ctx, pos[msk], s, "keltner_pb_M15"))
    return cooldown(pd.concat(out, ignore_index=True), ["setup", "side"], 30)


def gen_retracement(ctx: Ctx) -> pd.DataFrame:
    """Retracement of the last M15 impulse leg (swing low -> swing high >= 2.5 ATR, or mirror).
    After the leg's end is confirmed and until price leaves [SL, SH]: the first M5 bar that closes
    above the previous M5 high (bull trigger) while the deepest retracement so far is in
    [0.30, 0.80] -> long. ev_retr = deepest retracement fraction (for the Fibonacci check)."""
    f = ctx.tf["M15"]
    fr = fractals(f, 2)
    a, fpos = f["a"].to_numpy(), f["pos"].to_numpy()
    m5 = ctx.tf["M5"]
    p5, h5, l5, c5 = (m5[k].to_numpy() for k in ("pos", "high", "low", "close"))
    rp, rs, rr, rl = [], [], [], []
    for nm, s in (("sh", 1), ("sl", -1)):            # up-leg ends at a swing high -> long pullback
        other = "sl" if nm == "sh" else "sh"
        for k in fr[nm + "_conf"]:
            if k >= len(f):
                continue
            end_px = fr[nm][k]
            start_px = fr[other][k]
            if not (np.isfinite(start_px) and fr[other + "_made"][k] < fr[nm + "_made"][k]):
                continue
            leg = (end_px - start_px) * s
            if leg < 2.5 * a[k]:
                continue
            j0 = np.searchsorted(p5, fpos[k], side="right")
            j1 = min(j0 + 96, len(p5))                   # 8 hours
            ext = end_px
            for j in range(j0, j1):
                ext = min(ext, l5[j]) if s > 0 else max(ext, h5[j])
                depth = (end_px - ext) * s / leg
                if depth >= 1.0 or (c5[j] - end_px) * s > 0:
                    break
                trig = (c5[j] > h5[j - 1]) if s > 0 else (c5[j] < l5[j - 1])
                if trig and 0.30 <= depth <= 0.80:
                    rp.append(p5[j]); rs.append(s); rr.append(depth); rl.append(leg / a[k])
                    break
    return _rows(ctx, rp, rs, "retrace_M15leg", retr=np.array(rr), leg_atr=np.array(rl))


def gen_momentum(ctx: Ctx) -> pd.DataFrame:
    out = []
    f = ctx.tf["M5"]
    o, h, lo, c, v, a, pos = (f[k].to_numpy() for k in ("open", "high", "low", "close", "vol", "a", "pos"))
    rng = h - lo
    atr5 = pd.Series(f["atr14"].to_numpy()).shift(1).to_numpy()
    body = c - o
    with np.errstate(invalid="ignore", divide="ignore"):
        exp = (rng >= 2.0 * atr5) & (np.abs(body) >= 0.6 * rng)
        out.append(_rows(ctx, pos[exp], np.sign(body[exp]), "rangeexp_M5", rng_x=(rng / atr5)[exp]))
        # 4 consecutive M5 bars closing in one direction, net move >= 1 ATR15; fire when the run reaches 4
        d = np.sign(np.diff(c, prepend=np.nan))
        same = pd.Series(d)
        run = same.groupby((same != same.shift()).cumsum()).cumcount().to_numpy() + 1
        net = c - np.r_[np.full(4, np.nan), c[:-4]]
        cons = (run == 4) & (d != 0) & (np.abs(net) >= 1.0 * a) & (np.sign(net) == d)
        out.append(_rows(ctx, pos[cons], d[cons], "consec4_M5"))
        # tick-volume spike: >= 3x the median of the previous 48 M5 bars with a real body
        med = pd.Series(v).rolling(48).median().shift(1).to_numpy()
        spk = (v >= 3 * med) & (np.abs(body) >= 0.3 * a)
        out.append(_rows(ctx, pos[spk], np.sign(body[spk]), "volspike_M5", vol_x=(v / med)[spk]))
    # volatility regime transition on M15: ATR(4)/ATR(48) crosses above 2 -> follow the last-hour move
    q = ctx.tf["M15"]
    r = (atr(q, 4) / atr(q, 48)).to_numpy()
    cq = q["close"].to_numpy()
    with np.errstate(invalid="ignore"):
        x = (r >= 2.0) & (np.r_[np.nan, r[:-1]] < 2.0)
    side = np.sign(cq - np.r_[np.full(4, np.nan), cq[:-4]])
    out.append(_rows(ctx, q["pos"].to_numpy()[x], side[x], "volexp_M15"))
    return cooldown(pd.concat(out, ignore_index=True), ["setup", "side"], 15)


def _anchored_vwap(ctx: Ctx, start_mod: int, end_mod: int):
    m = ctx.m
    mod = m["mod"].to_numpy()
    day = _day_id(m.index)
    inside = (mod >= start_mod) & (mod < end_mod)
    p = ((m["high"] + m["low"] + m["close"]) / 3).to_numpy()
    v = m["tick_volume"].to_numpy().astype(float) * inside
    g = pd.Series(day)
    cv = pd.Series(v).groupby(g).cumsum().to_numpy()
    cpv = pd.Series(v * p).groupby(g).cumsum().to_numpy()
    cpv2 = pd.Series(v * p * p).groupby(g).cumsum().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = cpv / cv
        sd = np.sqrt(np.maximum(cpv2 / cv - vw ** 2, 0))
    vw[~inside] = np.nan
    return vw, sd


def gen_meanrev(ctx: Ctx) -> pd.DataFrame:
    out = []
    f = ctx.tf["M5"]
    c, a, pos = f["close"].to_numpy(), f["a"].to_numpy(), f["pos"].to_numpy()
    mod5 = ctx.m["mod"].to_numpy()[pos]
    for nm, (s0, s1) in (("day", (60, 1380)), ("lon", (600, 1380)), ("ny", (930, 1380))):
        vw, sd = _anchored_vwap(ctx, s0, s1)
        vw5, sd5 = vw[pos], np.maximum(sd[pos], 0.5 * a)     # floor: early-session sigma is tiny
        z = (c - vw5) / sd5
        zp = np.r_[np.nan, z[:-1]]
        ok = mod5 >= s0 + 60
        with np.errstate(invalid="ignore"):
            up = ok & (z >= 2) & (zp < 2)
            dn = ok & (z <= -2) & (zp > -2)
        for msk, s in ((up, -1), (dn, 1)):
            out.append(_rows(ctx, pos[msk], s, f"vwapz_{nm}", z=z[msk], dist_atr=((c - vw5) / a)[msk]))
    # Bollinger(20, 2.5) M5: first close outside -> fade
    cs = pd.Series(c)
    mid, sd = cs.rolling(20).mean().to_numpy(), cs.rolling(20).std().to_numpy()
    zb = (c - mid) / sd
    zbp = np.r_[np.nan, zb[:-1]]
    with np.errstate(invalid="ignore"):
        for msk, s in (((zb > 2.5) & (zbp <= 2.5), -1), ((zb < -2.5) & (zbp >= -2.5), 1)):
            out.append(_rows(ctx, pos[msk], s, "bb25_M5_fade", z=zb[msk]))
    # Bollinger(20, 2) M15: close back inside after a close outside -> fade
    q = ctx.tf["M15"]
    cq = q["close"]
    zq = ((cq - cq.rolling(20).mean()) / cq.rolling(20).std()).to_numpy()
    zqp = np.r_[np.nan, zq[:-1]]
    with np.errstate(invalid="ignore"):
        for msk, s in (((zqp > 2) & (zq <= 2), -1), ((zqp < -2) & (zq >= -2), 1)):
            out.append(_rows(ctx, q["pos"].to_numpy()[msk], s, "bb2_M15_reentry", z=zq[msk]))
    # RSI14 M5 back inside 75/25
    r = _rsi(c, 14)
    rp = np.r_[np.nan, r[:-1]]
    with np.errstate(invalid="ignore"):
        for msk, s in (((rp > 75) & (r <= 75), -1), ((rp < 25) & (r >= 25), 1)):
            out.append(_rows(ctx, pos[msk], s, "rsi_M5_reentry", rsi=r[msk]))
    return cooldown(pd.concat(out, ignore_index=True), ["setup", "side"], 30)


def gen_fvg(ctx: Ctx) -> pd.DataFrame:
    """3-bar fair value gaps on M5 and M15 (size >= 0.10 ATR15), alive 24 bars of their TF.
    retrace: first M5 bar that trades into the gap and closes outside it on the gap's side -> with the gap.
    invert:  first M5 close beyond the far edge -> against the gap."""
    out = []
    m5 = ctx.tf["M5"]
    p5, h5, l5, c5 = (m5[k].to_numpy() for k in ("pos", "high", "low", "close"))
    for tfn in ("M5", "M15"):
        f = ctx.tf[tfn]
        h, lo, a, pos = (f[k].to_numpy() for k in ("high", "low", "a", "pos"))
        h2, l2 = np.r_[np.nan, np.nan, h[:-2]], np.r_[np.nan, np.nan, lo[:-2]]
        with np.errstate(invalid="ignore"):
            bull = (lo - h2) >= 0.10 * a          # gap [h2, lo]
            bear = (l2 - h) >= 0.10 * a           # gap [h, l2]
        span = 24 * (1 if tfn == "M5" else 3)
        for ks, s in ((np.flatnonzero(bull), 1), (np.flatnonzero(bear), -1)):
            for k in ks:
                top, bot = (lo[k], h2[k]) if s > 0 else (l2[k], h[k])
                j0 = np.searchsorted(p5, pos[k], side="right")
                j1 = min(j0 + span, len(p5))
                if j0 >= j1:
                    continue
                if s > 0:
                    touch = l5[j0:j1] <= top
                    inv = c5[j0:j1] < bot
                    ok = touch & (c5[j0:j1] > top)
                else:
                    touch = h5[j0:j1] >= bot
                    inv = c5[j0:j1] > top
                    ok = touch & (c5[j0:j1] < bot)
                i_inv = int(np.argmax(inv)) if inv.any() else 10**9
                i_ok = int(np.argmax(ok)) if ok.any() else 10**9
                if i_ok < i_inv:
                    out.append((p5[j0 + i_ok], s, f"fvg{tfn}_retrace", (top - bot) / a[k]))
                elif i_inv < 10**9:
                    out.append((p5[j0 + i_inv], -s, f"fvg{tfn}_invert", (top - bot) / a[k]))
    if not out:
        return pd.DataFrame()
    d = pd.DataFrame(out, columns=["pos", "side", "setup", "gap"])
    parts = [_rows(ctx, g["pos"].to_numpy(), g["side"].to_numpy(), s, gap_atr=g["gap"].to_numpy())
             for s, g in d.groupby("setup")]
    return cooldown(pd.concat(parts, ignore_index=True), ["setup", "side"], 15)


def _local_event_pos(ctx: Ctx, tz: str, hhmm: str, offset_min: int) -> pd.DataFrame:
    """M1 position of the bar starting `offset_min` minutes after a local market time, each day,
    plus the position of the bar at the event time itself."""
    idx = ctx.m.index
    days = pd.DatetimeIndex(np.unique(idx.normalize()))
    hh, mm = map(int, hhmm.split(":"))
    loc = (days + pd.Timedelta(hours=hh, minutes=mm)).tz_localize(tz, nonexistent="shift_forward",
                                                                    ambiguous=False)
    srv = loc.tz_convert(SERVER_TZ).tz_localize(None)
    p0 = idx.searchsorted(srv)
    p1 = idx.searchsorted(srv + pd.Timedelta(minutes=offset_min)) - 1      # last bar before T+offset
    ok = (p0 < len(idx)) & (p1 < len(idx)) & (p1 > p0)
    p0, p1, srv = p0[ok], p1[ok], srv[ok]
    t0 = idx[p0]
    good = (t0 - srv) < pd.Timedelta(minutes=2)          # the market was open at the event time
    return pd.DataFrame({"p0": p0[good], "p1": p1[good]})


TIME_EVENTS = {   # name: (tz, local time)
    "tokyo": ("Asia/Tokyo", "09:00"), "shanghai": ("Asia/Shanghai", "09:00"),
    "frankfurt": ("Europe/Berlin", "08:00"), "london": ("Europe/London", "08:00"),
    "lbma_am": ("Europe/London", "10:30"), "comex": ("America/New_York", "08:20"),
    "nydata": ("America/New_York", "08:30"), "nyse": ("America/New_York", "09:30"),
    "lbma_pm": ("Europe/London", "15:00"), "lon_close": ("Europe/London", "16:00"),
}


def gen_time(ctx: Ctx, offset: int = 15, min_move: float = 0.25) -> pd.DataFrame:
    """Opening drive: at T+15 min, if |close - open(T)| >= 0.25 ATR15, emit a continuation AND a fade."""
    o, c = ctx.m["open"].to_numpy(), ctx.m["close"].to_numpy()
    a = ctx.m["atr15"].to_numpy()
    out = []
    for name, (tz, hm) in TIME_EVENTS.items():
        ev = _local_event_pos(ctx, tz, hm, offset)
        p0, p1 = ev["p0"].to_numpy(), ev["p1"].to_numpy()
        mv = (c[p1] - o[p0]) / a[p1]
        k = np.abs(mv) >= min_move
        s = np.sign(mv[k])
        out.append(_rows(ctx, p1[k], s, f"time_{name}_cont", move_atr=mv[k]))
        out.append(_rows(ctx, p1[k], -s, f"time_{name}_fade", move_atr=mv[k]))
    return pd.concat(out, ignore_index=True)


def gen_news_after(ctx: Ctx, min_move: float = 0.5) -> pd.DataFrame:
    """At the end of a category A/B block window: move since the window start; if >= 0.5 ATR15
    emit a continuation AND a fade (decision on the last blocked bar, entry on the first free one)."""
    ev = news_events()
    idx = ctx.m.index
    ev = ev[(ev["t"] >= idx[0]) & (ev["t"] <= idx[-1])].copy()
    pre = np.array([NEWS_WINDOWS.get(e, NEWS_B_WINDOW)[0] if c == "A" else NEWS_B_WINDOW[0]
                    for e, c in zip(ev["event"], ev["cat"])])
    post = np.array([NEWS_WINDOWS.get(e, NEWS_B_WINDOW)[1] if c == "A" else NEWS_B_WINDOW[1]
                     for e, c in zip(ev["event"], ev["cat"])])
    ev["ws"] = ev["t"] - pd.to_timedelta(pre, unit="m")
    ev["we"] = ev["t"] + pd.to_timedelta(post, unit="m")
    g = ev.groupby("t").agg(ws=("ws", "min"), we=("we", "max"), cat=("cat", "min")).reset_index()
    blocked = ctx.m["entry_blocked"].to_numpy()
    c = ctx.m["close"].to_numpy()
    a = ctx.m["atr15"].to_numpy()
    ps = idx.searchsorted(g["ws"].to_numpy()) - 1
    pe = idx.searchsorted(g["we"].to_numpy()) - 1
    ok = (ps >= 0) & (pe + 1 < len(idx)) & (pe > ps)
    g, ps, pe = g[ok], ps[ok], pe[ok]
    free = ~blocked[np.minimum(pe + 1, len(idx) - 1)]      # overlapping windows: skip if still blocked
    g, ps, pe = g[free], ps[free], pe[free]
    mv = (c[pe] - c[ps]) / a[pe]
    k = np.abs(mv) >= min_move
    s = np.sign(mv[k])
    cat = g["cat"].to_numpy()[k]
    return pd.concat([_rows(ctx, pe[k], s, "news_cont", move_atr=mv[k], cat=cat),
                      _rows(ctx, pe[k], -s, "news_fade", move_atr=mv[k], cat=cat)], ignore_index=True)


def gen_gap(ctx: Ctx, min_gap: float = 0.3) -> pd.DataFrame:
    """Daily re-open gap (01:00 open vs previous trading day's last close), >= 0.3 ATR15:
    at the close of the first bar, emit fade (toward the fill) and go (away). ev_weekly marks Mondays."""
    m = ctx.m
    day = _day_id(m.index)
    first = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    first = first[first > 0]
    o, c, a = m["open"].to_numpy(), m["close"].to_numpy(), m["atr15"].to_numpy()
    gap = (o[first] - c[first - 1]) / a[first - 1]
    k = np.abs(gap) >= min_gap
    p, s = first[k], np.sign(gap[k])
    wk = (m["dow"].to_numpy()[p] == 0).astype(int)
    return pd.concat([_rows(ctx, p, -s, "gap_fill", gap_atr=gap[k], weekly=wk),
                      _rows(ctx, p, s, "gap_go", gap_atr=gap[k], weekly=wk)], ignore_index=True)


FAMILIES = {
    "key_levels": gen_key_levels, "round": gen_round, "swings": gen_swings, "equal_hl": gen_equal_hl,
    "double": gen_double, "compression": gen_compression, "pullbacks": gen_pullbacks,
    "retracement": gen_retracement, "momentum": gen_momentum, "meanrev": gen_meanrev, "fvg": gen_fvg,
    "time": gen_time, "news_after": gen_news_after, "gap": gen_gap,
}


def generate(ctx: Ctx, families=None, verbose=True) -> pd.DataFrame:
    import time
    parts = []
    for name, fn in FAMILIES.items():
        if families and name not in families:
            continue
        t0 = time.time()
        d = fn(ctx)
        d["family"] = name
        parts.append(d)
        if verbose:
            print(f"  {name:12s} {len(d):8d} rows  {time.time() - t0:5.1f}s", flush=True)
    out = pd.concat(parts, ignore_index=True).sort_values(["t", "setup"]).reset_index(drop=True)
    out.insert(0, "event_id", np.arange(len(out)))
    return out


def dedup(c: pd.DataFrame, minutes: int = 5) -> pd.DataFrame:
    """Causal de-duplication: same-bar same-side candidates are merged into one row
    (ev_setups lists them, n_conf counts them); a merged row is dropped if a same-side row was kept
    in the previous `minutes`. Returns the kept rows."""
    c = c.sort_values(["pos", "side", "setup"])
    g = c.groupby(["pos", "side"], sort=False)
    first = g.head(1).copy()
    agg = c.drop_duplicates(["pos", "side", "setup"]).groupby(["pos", "side"], sort=False)["setup"]
    first["ev_setups"] = agg.agg("|".join).to_numpy()
    first["ev_n_conf"] = agg.size().to_numpy()
    first = first.sort_values("t").reset_index(drop=True)
    keep = cooldown(first.assign(_k=0), ["_k", "side"], minutes).drop(columns="_k")
    return keep


# ----------------------------------------------------------------------------- recommended v1 catalogue
# Chosen on DEV evidence (DESIGN.md section 3): drop setups with negative gross lift vs matched random
# entries and heavy overlap (M5/M15 swings, Donchian-12, NR7, FVG-M5, consec4, volspike, keltner, RSI,
# BB-M15 re-entry, double top, $5 grid, daily gap); Donchian-48 is emitted on the FADE side.
V1_DROP_PREFIX = ("swingM5_", "swingM15_", "donchian12_", "nr7H1_", "fvgM5_", "fvgM15_invert", "consec4_",
                  "volspike_", "keltner_", "rsi_", "bb2_M15", "double_", "gap_", "emapb_H1")


def generate_v1(ctx: Ctx, verbose=False) -> pd.DataFrame:
    c = generate(ctx, verbose=verbose)
    c = c[~c["setup"].str.startswith(V1_DROP_PREFIX)]
    rnd = c["setup"].str.startswith("round_")
    c = c[~rnd | (c["ev_round_class"].fillna(0).astype(float) >= 10)].copy()
    d48 = c["setup"].eq("donchian48_break")
    c.loc[d48, "side"] = -c.loc[d48, "side"]
    c.loc[d48, "setup"] = "donchian48_fade"
    c = c.sort_values(["t", "setup"]).reset_index(drop=True)
    c["event_id"] = np.arange(len(c))
    return c
