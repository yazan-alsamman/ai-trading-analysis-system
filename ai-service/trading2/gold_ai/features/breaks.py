"""features_brk_v1: level-break features (plan: gold_ai/plans/EL_PLAN.md section 3).

Levels known at the decision time:
  PD  previous NY trading day high / low
  PW  previous trading week high / low (weeks of the trading-day date, Mon..Sun)
  AS  Asia range of the current trading day = M1 bars with NY time in [18:00, 02:00); defined only
      for bars at or after 02:00 NY (NaN during the Asia window itself)
  H4  high / low of the last completed H4 bar (server clock, avail_utc <= bar close)
  R25 multiples of $25
A break up of level L at M1 bar k: close[k-1] <= L < close[k], both bars in the same trading day
(the level is the one valid at bar k). A break down: close[k-1] >= L > close[k].
Features (BUY view) at decision bar i: log1p minutes since the last break today (NaN if none),
and counts of breaks today. SELL view = swap of up/down.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.bars import asof, build_tf

VERSION = "features_brk_v1"
LEVELS = ("pd", "pw", "as", "h4", "r25")
_R = [*[(f"up_{x}", f"swap:dn_{x}") for x in LEVELS], *[(f"dn_{x}", f"swap:up_{x}") for x in LEVELS],
      ("n_up_today", "swap:n_dn_today"), ("n_dn_today", "swap:n_up_today")]
FEATURES = dict(_R)
NAMES = list(FEATURES)
ONE_MIN = pd.Timedelta(minutes=1)


def mirror(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for name, rule in FEATURES.items():
        if name in df:
            out[name] = df[rule[5:]]
    return out


def _levels(b: pd.DataFrame) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """(upper, lower) level valid at each M1 bar."""
    td = b["tday"]
    h, l = b["high"], b["low"]
    daily = pd.DataFrame({"hi": h.groupby(td).max(), "lo": l.groupby(td).min()})
    prev = daily.shift(1)
    tdn = td.to_numpy()
    out = {"pd": (prev["hi"].reindex(tdn).to_numpy(), prev["lo"].reindex(tdn).to_numpy())}
    wk = pd.DatetimeIndex(daily.index).to_period("W-SUN")
    weekly = daily.groupby(wk).agg(hi=("hi", "max"), lo=("lo", "min")).shift(1)
    wk_bar = pd.DatetimeIndex(tdn).to_period("W-SUN")
    out["pw"] = (weekly["hi"].reindex(wk_bar).to_numpy(), weekly["lo"].reindex(wk_bar).to_numpy())
    mod = b["ny_mod"].to_numpy()
    asia = (mod >= 18 * 60) | (mod < 2 * 60)
    ah = h.where(asia).groupby(td).max().reindex(tdn).to_numpy()
    al = l.where(asia).groupby(td).min().reindex(tdn).to_numpy()
    ok = (mod >= 2 * 60) & (mod < 17 * 60)                 # Asia window of this trading day is complete
    out["as"] = (np.where(ok, ah, np.nan), np.where(ok, al, np.nan))
    h4 = asof(b.index + ONE_MIN, build_tf(b, "H4"), ["high", "low"])
    out["h4"] = (h4["high"].to_numpy(), h4["low"].to_numpy())
    return out


def _last_and_count(flag: np.ndarray, tdn: np.ndarray, pos: np.ndarray):
    """Per bar: index of the last flagged bar in the same trading day (NaN if none), and the running count."""
    s = pd.Series(np.where(flag, pos, np.nan))
    last = s.groupby(tdn).ffill().to_numpy()
    cnt = pd.Series(flag.astype(np.int32)).groupby(tdn).cumsum().to_numpy()
    return last, cnt


def break_flags(b: pd.DataFrame):
    """Per M1 bar and level family: (break up, break down) boolean arrays."""
    c = b["close"].to_numpy(np.float64)
    cp = np.r_[np.nan, c[:-1]]
    tdn = b["tday"].to_numpy()
    same = np.r_[False, tdn[1:] == tdn[:-1]]
    ups, dns = {}, {}
    with np.errstate(invalid="ignore"):
        for x, (hi, lo) in _levels(b).items():
            ups[x] = same & (cp <= hi) & (hi < c)
            dns[x] = same & (cp >= lo) & (lo > c)
        ups["r25"] = same & (25.0 * (np.ceil(c / 25.0) - 1.0) >= cp)
        dns["r25"] = same & (25.0 * (np.floor(c / 25.0) + 1.0) <= cp)
    return ups, dns


def break_features(b: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """b: sampler.prepare_bars output. g: decision grid with i, t_dec."""
    i = g["i"].to_numpy()
    tdn = b["tday"].to_numpy()
    pos = np.arange(len(b), dtype=np.float64)
    tmin = b.index.as_unit("ns").asi8 // 60_000_000_000 + 1          # bar close, in minutes
    tdec = pd.DatetimeIndex(g["t_dec"]).as_unit("ns").asi8 // 60_000_000_000
    ups, dns = break_flags(b)
    F = {}
    n_up = np.zeros(len(b), np.int64)
    n_dn = np.zeros(len(b), np.int64)
    for x in LEVELS:
        for name, fl, tot in ((f"up_{x}", ups[x], n_up), (f"dn_{x}", dns[x], n_dn)):
            last, cnt = _last_and_count(fl, tdn, pos)
            tot += cnt
            li = last[i]
            ok = np.isfinite(li)
            mins = np.full(len(i), np.nan)
            mins[ok] = tdec[ok] - tmin[li[ok].astype(np.int64)]
            F[name] = np.log1p(mins)
    F["n_up_today"] = n_up[i].astype(np.float64)
    F["n_dn_today"] = n_dn[i].astype(np.float64)
    return pd.DataFrame(F)[NAMES]
