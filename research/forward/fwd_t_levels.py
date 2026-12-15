"""FORWARD runner: TRIAD's T_LEVELS brain (trading_senior scripts/newinfo1.py, arm BASE), without editing it.

Rule (as newinfo1.levels_trades + levels_arm): v1.2 level breaks, stop 1.5 x H1 ATR, news exits from the DEV calendar
only (cal_mod.load(): no news exits after 2026-01-10, as in the stored book); yearly LightGBM classifier on r > 0
(year Y trained on years < Y, 2026 and later use the model trained before 2026); fixed thresholds from the 2019-22
out-of-sample scores (top 5% weight 1, top 2% weight 2); portfolio max 3 open.
History = the stored trading_senior trade table (newinfo1_levels_t / _X, read only); new days are built here.

    python research/forward/fwd_t_levels.py check
    python research/forward/fwd_t_levels.py forward OPEN-FORWARD      (only with the owner's go-ahead)
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fwd_common as C  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.pipeline import PARAMS, apply_v12, build_trades  # noqa: E402


def history():
    t = pd.read_parquet(C.TS_P / "newinfo1_levels_t.parquet"); X = pd.read_parquet(C.TS_P / "newinfo1_levels_X.parquet")
    return t, X.reset_index(drop=True)


def models(t, X):
    year = t.entry_time.dt.year.clip(upper=2026).to_numpy(); y = (t.r > 0).astype(int).to_numpy()
    M, p = {}, np.full(len(t), np.nan)
    for Y in range(2019, 2027):
        tr, te = year < Y, year == Y
        M[Y] = LGBMClassifier(**PARAMS).fit(X[tr], y[tr]); p[te] = M[Y].predict_proba(X[te])[:, 1]
    ref = p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)]
    return M, p, ref


def book(t, p, ref, b):
    d = apply_v12(t, p, ref, b, COST)
    return pd.DataFrame({"t": pd.to_datetime(d.entry_time.to_numpy(), utc=True), "exit_time": b.index[d.exit_idx.to_numpy()],
                         "side": d.side.to_numpy(), "r": d.r.to_numpy(), "u": d.w.to_numpy() * 1.0})


def forward(start: pd.Timestamp, end: pd.Timestamp, key: str | None = None) -> pd.DataFrame:
    th, Xh = history()
    M, _, ref = models(th, Xh)
    b = C.bars(end, key)
    with C.stable_sorts():
        t, X = build_trades(b, cal_mod.load(), COST, 25.0, k=1.5)
    new = (t.entry_time >= start).to_numpy()
    t, X = t[new].reset_index(drop=True), X[new].reset_index(drop=True)
    yr = t.entry_time.dt.year.clip(upper=2026).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in sorted(set(yr)):
        p[yr == Y] = M[Y].predict_proba(X[yr == Y])[:, 1]
    return book(t, p, ref, b)


def check() -> None:
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    t0 = time.time()
    saved = pd.read_parquet(C.TS_P / "newinfo1_levels_BASE.parquet")
    th, Xh = history(); _, p, ref = models(th, Xh)
    sys.path.insert(0, "D:/forward_sandbox/trading_senior/scripts")   # code copy; it reads the trading_senior data
    import factory_common  # noqa: E402  (only to reproduce: the stored book used these bars)
    D = factory_common.load()
    d = apply_v12(th, p, ref, D["bars"], COST); d = d[(d.entry_time >= "2019-01-01") & (d.entry_time < "2026-11-06")]
    rb = pd.DataFrame({"t": pd.to_datetime(d.entry_time.to_numpy(), utc=True), "side": d.side.to_numpy(), "r": d.r.to_numpy(), "u": d.w.to_numpy() * 1.0})
    say(f"[1] stored table + models vs stored BASE book: {C.cmp(saved, rb, 't', 'r', 'u')}  ({time.time() - t0:.0f}s)")
    F = forward(C.PSEUDO_START, C.HIST_END)
    say(f"[2] pseudo-forward 2026-10-06..11-05, stored vs runner: {C.cmp(saved[saved.t >= C.PSEUDO_START], F, 't', 'r', 'u')}  ({time.time() - t0:.0f}s)")
    c0 = pd.Timestamp("2026-10-19", tz="UTC")
    Z = forward(C.PSEUDO_START, pd.Timestamp("2026-10-20", tz="UTC"))
    say(f"[3] bars cut 2026-10-20, new trades before 10-19, full vs cut: {C.cmp(F[F.t < c0], Z[Z.t < c0], 't', 'r', 'u')}  ({time.time() - t0:.0f}s)")
    C.write_report("fwd_t_levels_check.txt", L)


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    elif sys.argv[1:2] == ["forward"]:
        os.makedirs(C.OUT, exist_ok=True)
        d = forward(C.HIST_END, C.FWD_END, sys.argv[2] if len(sys.argv) > 2 else None)
        d.to_parquet(os.path.join(C.OUT, "t_levels_forward.parquet")); print(len(d), d.t.max())
