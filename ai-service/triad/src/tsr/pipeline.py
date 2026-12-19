"""The v1.2 pipeline as reusable functions, for any instrument.

events (level breaks) → orders (stop k×H1 ATR, no TP, exit 5 min before USD high news or 16:55 NY)
→ simulated trades + features → walk-forward model scores → v1.2 rules
(top 5% by score percentile, top 2% at 2×, up to 3 open positions).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from .backtest import simulate
from .costs import CostModel
from .features import context_arrays, event_features, next_news_utc
from .levels import build_levels, htf_atr
from .portfolio import run_portfolio
from .setups import LEVEL_GROUPS, level_events, make_orders

GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
PARAMS = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")


def build_trades(bars: pd.DataFrame, cal: pd.DataFrame, cost: CostModel, round_step: float,
                 k: float = 1.5, archetype: str = "break", tp_r: float = np.nan,
                 time_stop: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """archetype 'break' = v1.2 entries; 'fade' = resting limit at the level against the approach."""
    lv = build_levels(bars, round_step=round_step)
    ev = level_events(bars, lv)
    prefix = "break" if archetype == "break" else "touch"
    ev = ev[ev.kind.str.startswith(prefix)].copy()
    return trades_from_events(bars, cal, cost, ev, lv=lv, k=k, archetype=archetype, tp_r=tp_r, time_stop=time_stop)


def trades_from_events(bars: pd.DataFrame, cal: pd.DataFrame, cost: CostModel, ev: pd.DataFrame,
                       lv: pd.DataFrame | None = None, round_step: float = 25.0, k: float = 1.5,
                       archetype: str = "break", tp_r: float = np.nan, time_stop: int = 0,
                       group_code: dict | None = None, news_exit: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Shared path: events → orders (news + 16:55 NY exits) → simulated trades + v1.2 features.
    Extra event columns (beyond the order fields) are carried into the returned trades."""
    lv = build_levels(bars, round_step=round_step) if lv is None else lv
    atr_h1 = htf_atr(bars, "1h", 24)
    arr = context_arrays(bars, lv)
    ev = ev.copy()
    ev["day"] = lv["day"].to_numpy()[ev["i"].to_numpy()]
    ev = ev.sort_values("i").reset_index(drop=True)
    ev["breaks_before"] = ev.groupby("day").cumcount()  # earlier events of this type today
    mins = lv["mins"].to_numpy()[ev.i.to_numpy()]
    ev = ev[(mins >= 30) & (mins < 22 * 60)].reset_index(drop=True)
    extra = [c for c in ev.columns if c not in ("i", "kind", "level", "group", "level_col", "day")]
    o = make_orders(bars, ev, archetype, k * atr_h1, tp_r, time_stop)  # carries `eid` = row of ev
    o = o.join(ev[extra], on="eid")
    sig_ts = bars.index[o.sig_i.to_numpy()]
    fe = pd.DatetimeIndex(o.force_exit_ts)
    nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    if news_exit:
        o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    codes = group_code or GROUP_CODE
    X = event_features(arr, o.sig_i.to_numpy(), o.side.to_numpy(), o.level.to_numpy(),
                       o.group.map(codes).fillna(-1).to_numpy(), o.breaks_before.to_numpy())
    t = simulate(bars, o, cost)
    keep = t.filled.to_numpy()
    t = t[keep].reset_index(drop=True)
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    t.loc[t.entry_time < pd.Timestamp("2019-01-01", tz="UTC"), "period"] = "train-only"
    return t, X[keep].reset_index(drop=True)


def walk_forward(t: pd.DataFrame, X: pd.DataFrame, years=range(2019, 2026)) -> tuple[np.ndarray, dict]:
    """Score year Y with a model trained on entries before Y. Returns scores and the per-year models."""
    year = t.entry_time.dt.year.clip(upper=max(years)).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    models = {}
    for Y in years:
        tr, te = year < Y, year == Y
        models[Y] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr])
        p[te] = models[Y].predict_proba(X[te])[:, 1]
    return p, models


def score_with(models: dict, t: pd.DataFrame, X: pd.DataFrame) -> np.ndarray:
    """Score trades with per-year models from elsewhere (e.g. gold models on silver trades)."""
    year = t.entry_time.dt.year.clip(upper=max(models)).to_numpy()
    p = np.full(len(t), np.nan)
    for Y, m in models.items():
        te = year == Y
        if te.any():
            p[te] = m.predict_proba(X[te])[:, 1]
    return p


def apply_v12(t: pd.DataFrame, p: np.ndarray, ref: np.ndarray, bars: pd.DataFrame, cost: CostModel,
              top: float = 5.0, top2x: float = 2.0, max_pos: int = 3) -> pd.DataFrame:
    """ref: reference score distribution that defines the percentiles (e.g. OOS 2019–22 scores)."""
    ref = np.sort(ref[np.isfinite(ref)])
    tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
    pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
    tt["w"] = np.select([pct <= top2x, pct <= top], [2.0, 1.0], 0.0)
    cand = tt[tt.w > 0]
    if cand.empty:
        return cand
    d = run_portfolio(cand, bars, cost, max_pos=max_pos, direction="any")
    d = d.merge(cand[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])
    d["pnl"] = d.w * d.r
    return d


def period_stats(d: pd.DataFrame, days: dict | None = None) -> pd.DataFrame:
    rows = []
    for per, g in d.groupby("period"):
        pnl = g.pnl.to_numpy() if "pnl" in g else g.r.to_numpy()
        w = g.w.to_numpy() if "w" in g else np.ones(len(g))
        eq = np.cumsum(pnl)
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0
        rows.append({"period": per, "trades": len(g), "per_day": len(g) / days[per] if days else np.nan,
                     "R_per_risk": pnl.sum() / w.sum(), "total_R": pnl.sum(), "max_dd_R": dd,
                     "flat_avg_r": g.r.mean(),
                     "t_flat": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)) if len(g) > 2 else np.nan})
    return pd.DataFrame(rows).set_index("period")
