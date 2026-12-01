"""INTRA-5 shared logic for research and live (docs/INTRA5.md, reports/intra5_nocap.md).

Candidates (both sides as rows): PULLBACK (60-min move ≥ 0.3 H1 ATR, 15-min the same way, 5-min against; 15-min cool-down per
side) and LEVEL (v1.2 first close-through breaks). Template: market at the next M1 open, stop 1 × H1 ATR, no TP, exit at 16:55 NY
or 5 min before the next USD high-impact release. Model (C+D, reports/intra5_cd.md): 3 LightGBM regressions on net R (clipped −1.2…4), mean prediction, trained monthly on the
previous 12 months; threshold = score quantile giving 5 rows/trading day over the previous 3 months' out-of-sample scores.
Book: one side per entry minute (higher score), no cap on open positions (user, 2026-11-27).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine.features import add_range_arrays, context_features
from .features import context_arrays, next_news_utc
from .levels import build_levels, day_end_utc, htf_atr
from .setups import level_events

GC = {"PD": 0, "PW": 1, "ASIA": 2, "H4": 3, "ROUND": 4}
CTX = ["hour", "mins", "vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "day_move", "prev_day_ret", "trend_h1",
       "trend_h4", "slope_h4", "candle_body", "tickvol_rel", "spread_rel", "mom_15", "mom_60", "mom_240", "pos_in_prev_day",
       "ahead_1", "behind_1", "ahead_2", "behind_2", "rng_15", "rng_60"]
FEAT = ["ctype", "lgroup", "bbefore", "side", "with_trigger"] + CTX      # identical order in training and live
STOP_ATR = 1.0
COOLDOWN = 15
PER_DAY = 5


def base(bars: pd.DataFrame) -> dict:
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
    okm = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
    return {"lv": lv, "A": A, "mins": mins, "day": day, "okm": okm}


def candidates(bars: pd.DataFrame, b: dict, start_i: int = 0) -> pd.DataFrame:
    """All candidates with i >= start_i (the PULLBACK cool-down chain is computed from the beginning of `bars`)."""
    c, A, okm, day = bars.close.to_numpy(), b["A"], b["okm"], b["day"]
    m60 = np.r_[np.full(60, np.nan), c[60:] - c[:-60]]
    m15 = np.r_[np.full(15, np.nan), c[15:] - c[:-15]]
    m5 = np.r_[np.full(5, np.nan), c[5:] - c[:-5]]
    with np.errstate(invalid="ignore"):
        up = okm & (m60 >= 0.3 * A) & (m15 > 0) & (m5 < 0)
        dn = okm & (m60 <= -0.3 * A) & (m15 < 0) & (m5 > 0)
    pb = []
    for side, mask in ((1, up), (-1, dn)):
        last = -10 ** 9
        for i in np.flatnonzero(mask):
            if i - last >= COOLDOWN:
                pb.append((i, side)); last = i
    P = pd.DataFrame(pb, columns=["i", "trig"]).assign(ctype=0, lgroup=-1, bbefore=-1)
    ev = level_events(bars, b["lv"])
    ev = ev[ev.kind.str.startswith("break")].copy()
    ev = ev[okm[ev.i.to_numpy()]]
    ev["day"] = day[ev.i.to_numpy()]
    ev = ev.sort_values(["i", "group", "level_col"], kind="stable")   # fixed tie order for same-minute breaks
    ev["bbefore"] = ev.groupby("day").cumcount()
    L = pd.DataFrame({"i": ev.i.to_numpy(), "trig": np.where(ev.kind == "break_up", 1, -1), "ctype": 1,
                      "lgroup": ev.group.map(GC).fillna(-1).to_numpy(), "bbefore": ev.bbefore.to_numpy()})
    C = pd.concat([P, L]).sort_values(["i", "ctype"], kind="stable").reset_index(drop=True)
    return C[C.i >= start_i].reset_index(drop=True)


def rows(bars: pd.DataFrame, b: dict, C: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """Both sides per candidate + features + the fixed stop distance and forced exit time."""
    C = C.copy(); C["cid"] = np.arange(len(C))
    R = pd.concat([C.assign(side=1), C.assign(side=-1)]).sort_values(["cid", "side"], kind="stable").reset_index(drop=True)
    R["with_trigger"] = (R.side == R.trig).astype(int)
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    F = context_features(a, R.i.to_numpy(), R.side.to_numpy())
    R = pd.concat([R, F[CTX].reset_index(drop=True)], axis=1)
    i = R.i.to_numpy()
    R["sig_close"] = bars.index[i] + pd.Timedelta(minutes=1)
    R["sl_dist"] = STOP_ATR * b["A"][i]
    fe = day_end_utc(b["day"][i])
    nxt = next_news_utc(cal, pd.DatetimeIndex(R.sig_close)) - pd.Timedelta(minutes=5)
    R["force_exit"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    return R


def threshold(prev_scores: np.ndarray, n_trading_days: int) -> float:
    q = 1 - min(PER_DAY * n_trading_days / len(prev_scores), 1.0)
    return float(np.quantile(prev_scores, q))


def predict(models, X: pd.DataFrame) -> np.ndarray:
    """C+D score = mean expected R of the seed models (a single classifier artifact is still accepted)."""
    if not isinstance(models, (list, tuple)):
        return models.predict_proba(X)[:, 1]
    return np.mean([m.predict(X) for m in models], axis=0)
