"""Placeholder candidate events for prototyping the filter (NOT a strategy).

One pseudo-event per M15 decision row of data/processed/ml_dataset.parquet
(DEV only, HOLDOUT never read). Geometry follows the shared interface:
  side      = sign of the last-hour return (ret_4), +1 if 0 (a momentum candidate)
  entry     = market at the open of the next M1 bar (long at ask, short at bid)
  sl / tp   = entry -/+ side * B, B = 0.15 * atr_d   (1:1, symmetric)
  max_bars  = 240 M1 bars (4h); forced flat 23:45, Friday 23:30, data gaps > 30 min
Label (net, engine conventions): R_px = B + commission; r = (exit-entry)*side - comm) / R_px;
same-bar SL+TP -> SL; gap through SL fills at open. win = r > 0.
Because the times are structure-free (every 15 min), these events double as the
"random-time" control the real generator must beat.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research"))
from engine.config import PERIODS, POINT, Costs, NEWS_WINDOWS, NEWS_B_WINDOW  # noqa: E402
from engine.data import news_events  # noqa: E402

DEV_END = PERIODS["DEV"][1]
B_ATR = 0.15
MAX_BARS = 240
GAP_MIN = 30


def load_m1_dev(end=DEV_END) -> pd.DataFrame:
    """Same columns as engine.data.load_bars (recorded spread), but rows after
    `end` are filtered inside the parquet reader: HOLDOUT rows never reach Python."""
    costs = Costs()
    m = pd.read_parquet(ROOT / "data/processed/gold_m1.parquet", filters=[("time", "<=", pd.Timestamp(end))])
    day = m.index.normalize()
    dr = m["high"].groupby(day).max() - m["low"].groupby(day).min()
    m["atr_d"] = dr.rolling(20).mean().shift(1).reindex(day).to_numpy()
    m = m.dropna(subset=["atr_d"])
    sp = m["spread"].where(m["spread"] > 0).ffill().bfill()
    m["spread_px"] = (sp + costs.safety_pts) * POINT
    m["mod"] = m.index.hour * 60 + m.index.minute
    m["dow"] = m.index.dayofweek
    return m


def load_ml_rows(end=DEV_END) -> pd.DataFrame:
    ds = pd.read_parquet(ROOT / "data/processed/ml_dataset.parquet")
    return ds[ds["t"] <= pd.Timestamp(end)].copy()


def news_blocked(times: np.ndarray, end=DEV_END) -> np.ndarray:
    ev = news_events()
    ev = ev[ev["t"] <= pd.Timestamp(end) + pd.Timedelta(days=1)]
    blocked = np.zeros(len(times), bool)
    for t, name, cat in ev[["t", "event", "cat"]].itertuples(index=False):
        pre, post = NEWS_WINDOWS.get(name, NEWS_B_WINDOW) if cat == "A" else NEWS_B_WINDOW
        a = np.searchsorted(times, np.datetime64(t - pd.Timedelta(minutes=pre)))
        b = np.searchsorted(times, np.datetime64(t + pd.Timedelta(minutes=post)))
        blocked[a:b] = True
    return blocked


def label_events(m1: pd.DataFrame, pos: np.ndarray, side: np.ndarray, B: np.ndarray, comm: float) -> pd.DataFrame:
    """Vectorised first-touch labels on M1 for market entries at bar pos+1."""
    o, h, l, c = (m1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    sp, mod, dow = m1["spread_px"].to_numpy(float), m1["mod"].to_numpy(), m1["dow"].to_numpy()
    tm = m1.index.to_numpy()
    n = len(o)
    e = pos + 1
    long = side > 0
    entry = np.where(long, o[e] + sp[e], o[e])
    sl = entry - side * B
    tp = entry + side * B
    k_exit = np.full(len(pos), -1)
    px_exit = np.full(len(pos), np.nan)
    reason = np.full(len(pos), "", dtype=object)
    mfe = np.zeros(len(pos))
    mae = np.zeros(len(pos))
    alive = np.ones(len(pos), bool)
    for j in range(MAX_BARS):
        k = np.minimum(e + j, n - 1)
        a = alive
        # exit side prices: long exits at bid, short exits at ask (bid + spread)
        hi = np.where(long, h[k], h[k] + sp[k])
        lo = np.where(long, l[k], l[k] + sp[k])
        op = np.where(long, o[k], o[k] + sp[k])
        fav = np.where(long, hi - entry, entry - lo)
        adv = np.where(long, entry - lo, hi - entry)
        mfe = np.where(a, np.maximum(mfe, fav), mfe)
        mae = np.where(a, np.maximum(mae, adv), mae)
        gap_sl = a & np.where(long, op <= sl, op >= sl) & (j > 0)
        hit_sl = a & ~gap_sl & np.where(long, lo <= sl, hi >= sl)
        hit_tp = a & ~gap_sl & ~hit_sl & np.where(long, hi >= tp, lo <= tp)
        for msk, px, rs in ((gap_sl, op, "sl_gap"), (hit_sl, sl, "sl"), (hit_tp, tp, "tp")):
            k_exit[msk], px_exit[msk], reason[msk] = k[msk], px[msk], rs
            alive &= ~msk
        a = alive
        nxt = np.minimum(k + 1, n - 1)
        gap = (k + 1 >= n) | ((tm[nxt] - tm[k]) > np.timedelta64(GAP_MIN, "m"))
        flat = (mod[k] >= 23 * 60 + 45) | ((dow[k] == 4) & (mod[k] >= 23 * 60 + 30))
        tout = a & (gap | flat | (j == MAX_BARS - 1))
        cl = np.where(long, c[k], c[k] + sp[k])
        k_exit[tout], px_exit[tout] = k[tout], cl[tout]
        reason[tout] = np.where(gap[tout], "gap", np.where(flat[tout], "flat", "time"))
        alive &= ~tout
        if not alive.any():
            break
    R = B + comm
    r = ((px_exit - entry) * side - comm) / R
    return pd.DataFrame({"entry_pos": e, "exit_pos": k_exit, "entry_price": entry, "sl": sl, "tp": tp,
                         "r": r, "win": (r > 0).astype(int), "mfe_r": mfe / R, "mae_r": mae / R,
                         "bars": k_exit - e + 1, "exit_reason": reason,
                         "t_exit": tm[k_exit] + np.timedelta64(1, "m")})   # exit known at bar close


def build_pseudo_events(end=DEV_END) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (events, X_raw) aligned by row. events follow the shared interface."""
    m1 = load_m1_dev(end)
    ds = load_ml_rows(end)
    pos = ds["pos"].to_numpy()
    assert np.allclose(m1["close"].to_numpy()[pos], ds["close"].to_numpy()), "pos mismatch with ml_dataset"
    ok = pos + MAX_BARS + 2 < len(m1)
    ds, pos = ds[ok], pos[ok]
    e_t = m1.index.to_numpy()[pos + 1]
    blocked = news_blocked(m1.index.to_numpy())[pos + 1]
    big_spread = m1["spread_px"].to_numpy()[pos + 1] > Costs().max_spread_pts * POINT
    keep = ~blocked & ~big_spread
    ds, pos = ds[keep], pos[keep]
    side = np.where(ds["ret_4"].to_numpy() >= 0, 1, -1)
    B = B_ATR * ds["atr_d"].to_numpy()
    lab = label_events(m1, pos, side, B, Costs().comm_px)
    ev = pd.DataFrame({
        "event_id": np.arange(len(ds)), "t": ds["t"].to_numpy(), "pos": pos, "setup": "pseudo_mom15",
        "side": side, "entry_kind": "market", "max_bars": MAX_BARS, "atr_ref": ds["atr_d"].to_numpy(),
        "ev_sl_atr": B_ATR, "ev_rr": 1.0,
        "ev_cost_r": (m1["spread_px"].to_numpy()[pos + 1] + Costs().comm_px) / (B + Costs().comm_px),
    })
    ev = pd.concat([ev, lab.reset_index(drop=True)], axis=1)
    X = ds.drop(columns=[c for c in ds.columns if c in ("t", "pos", "close", "atr_d")
                         or c.startswith(("fwd_", "y_"))]).reset_index(drop=True)
    return ev, X
