"""FORWARD runner: TRIAD's T_TREND brain (trading_senior INTRA-5 C+D book with a 2R target), without editing its code.

The stored book data/processed/intra5_cd_tp2_book.parquet has no saved writer; it is the chain
  scripts/intra5_build.py (rows: PULLBACK + v1.2 LEVEL candidates, both sides, stop 1 x H1 ATR, 16:55 NY / news exits)
  -> scripts/intra5_cd.py (monthly LightGBM regression on the previous 12 months, seeds 0-2, mean score)
  -> scripts/intra5_mgmt.py (threshold = 5 picks per trading day from the previous 3 months' scores, one side per
     entry minute = the higher score) + the TP2 variant (simulate with tp_r = 2) -> r_tp2, exit_idx_tp2.
build_rows() is intra5_build.py as a function (same code); the history rows and scores are the stored ones.

    python research/forward/fwd_t_trend.py check
    python research/forward/fwd_t_trend.py forward OPEN-FORWARD      (only with the owner's go-ahead)
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fwd_common as C  # noqa: E402
from tsr import calendar as cal_mod, config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW, CostModel  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402
from tsr.setups import level_events  # noqa: E402

STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
COST = GOLD_FXPRO_RAW


def bots_bars(end: pd.Timestamp) -> pd.DataFrame:
    """The bars trading_senior used (dev + lockbox + its own Oct-Nov bot export) - only to check the runner on
    2026-11-06..11-25, the days the stored book already covers."""
    b1 = C.load_bars("XAUUSD", allow_lockbox=True)
    b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
    b2 = b2[b2.index > b1.index[-1]]
    b = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
    return b[~b.index.duplicated()][lambda x: x.index < end]


def build_rows(bars: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """scripts/intra5_build.py, unchanged except that it is a function and does not write."""
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins = lv["mins"].to_numpy(); day = lv["day"].to_numpy()
    c = bars.close.to_numpy()
    okm = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
    m60 = np.r_[np.full(60, np.nan), c[60:] - c[:-60]]
    m15 = np.r_[np.full(15, np.nan), c[15:] - c[:-15]]
    m5 = np.r_[np.full(5, np.nan), c[5:] - c[:-5]]
    up = okm & (m60 >= 0.3 * A) & (m15 > 0) & (m5 < 0)
    dn = okm & (m60 <= -0.3 * A) & (m15 < 0) & (m5 > 0)
    pb = []
    for side, mask in ((1, up), (-1, dn)):
        last = -10 ** 9
        for i in np.flatnonzero(mask):
            if i - last >= 15:
                pb.append((i, side)); last = i
    P = pd.DataFrame(pb, columns=["i", "trig"]).assign(ctype=0, lgroup=-1, bbefore=-1)
    ev = level_events(bars, lv)
    ev = ev[ev.kind.str.startswith("break")].copy()
    ev = ev[okm[ev.i.to_numpy()]]
    ev["day"] = day[ev.i.to_numpy()]
    ev = ev.sort_values("i")
    ev["bbefore"] = ev.groupby("day").cumcount()
    GC = {"PD": 0, "PW": 1, "ASIA": 2, "H4": 3, "ROUND": 4}
    L = pd.DataFrame({"i": ev.i.to_numpy(), "trig": np.where(ev.kind == "break_up", 1, -1), "ctype": 1,
                      "lgroup": ev.group.map(GC).fillna(-1).to_numpy(), "bbefore": ev.bbefore.to_numpy()})
    Cc = pd.concat([P, L]).sort_values(["i", "ctype"]).reset_index(drop=True)
    Cc["cid"] = np.arange(len(Cc))
    R = pd.concat([Cc.assign(side=1), Cc.assign(side=-1)]).sort_values(["cid", "side"]).reset_index(drop=True)
    R["with_trigger"] = (R.side == R.trig).astype(int)
    ts = bars.index[R.i.to_numpy()]
    fe = day_end_utc(day[R.i.to_numpy()])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": 1.0 * A[R.i.to_numpy()],
                      "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": fe})
    for name, cm in (("", COST), ("_std", STD)):
        t = simulate(bars, o, cm)
        R["r" + name] = t.r.to_numpy()
        if name == "":
            for k in ("filled", "entry_idx", "exit_idx", "entry_px", "risk", "entry_time", "reason"):
                R[k] = t[k].to_numpy()
    a = add_range_arrays(context_arrays(bars, lv), bars)
    F = context_features(a, R.i.to_numpy(), R.side.to_numpy())
    R = pd.concat([R.reset_index(drop=True), F.drop(columns=["side"]).reset_index(drop=True)], axis=1)
    return R[R.filled].reset_index(drop=True)


def _md(R):
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    return R


def score_months(R: pd.DataFrame, p: np.ndarray, months, rows: np.ndarray) -> np.ndarray:
    """intra5_cd.reg for the given months, seeds 0-2, mean; only `rows` (a mask) get new scores."""
    X = R[intra5.FEAT]; y = R.r.clip(-1.2, 4.0)
    p = p.copy()
    for M in months:
        te = (R.m == M).to_numpy() & rows; tr = ((R.m >= M - 12) & (R.m < M)).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = np.mean([LGBMRegressor(**PARAMS, random_state=s).fit(X[tr], y[tr]).predict(X[te]) for s in (0, 1, 2)], axis=0)
    return p


def select(R: pd.DataFrame, p: np.ndarray, months) -> pd.DataFrame:
    """intra5_mgmt: 5/day threshold from the previous 3 months' scores, one side per entry minute."""
    allm = pd.period_range("2017-01", max(months), freq="M"); tdays = R.groupby("m").d.nunique()
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(allm):
        if k < 3 or M not in set(months):
            continue
        prev = R.m.isin(allm[k - 3:k]).to_numpy() & np.isfinite(p)
        sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(allm[k - 3:k]).sum())))
    return R[sel].assign(s=p[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx").reset_index(drop=True)


def tp2(B: pd.DataFrame, bars: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """intra5_mgmt's TP2 variant: same entry, stop and forced exit as the research row, target 2R."""
    idx = bars.index
    sig_i = B.entry_idx.to_numpy() - 1
    day = build_levels(bars, 25.0)["day"].to_numpy()
    fe = day_end_utc(day[sig_i])
    nxt = next_news_utc(cal, idx[sig_i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": idx[sig_i], "side": B.side.to_numpy(), "entry_type": "market", "sl_dist": B.risk.to_numpy(),
                      "time_stop_bars": 0, "force_exit_ts": fe, "tp_r": 2.0})
    t = simulate(bars, o, COST, atr=pd.Series(htf_atr(bars, "1h", 24).to_numpy(), index=idx))
    return B.assign(r_tp2=t.r.to_numpy(), exit_idx_tp2=t.exit_idx.to_numpy())[
        ["i", "side", "entry_idx", "exit_idx_tp2", "entry_time", "d", "m", "r_tp2", "s"]]


def stored():
    R = _md(pd.read_parquet(C.TS_P / "intra5_rows.parquet")); p = np.load(C.TS_P / "intra5_scores_regens.npy")
    return R, p


def forward(start: pd.Timestamp, bars: pd.DataFrame) -> pd.DataFrame:
    Rs, ps = stored()
    keep = (Rs.entry_time < start).to_numpy()
    cal = cal_mod.load_all()
    with C.stable_sorts():
        Rn = build_rows(bars, cal)
    Rn = _md(Rn[Rn.entry_time >= start].reset_index(drop=True))
    R = pd.concat([Rs[keep], Rn[Rs.columns]], ignore_index=True)
    new = np.r_[np.zeros(keep.sum(), bool), np.ones(len(Rn), bool)]
    months = sorted(set(Rn.m))
    p = score_months(R, np.r_[ps[keep], np.full(len(Rn), np.nan)], months, new)
    B = select(R, p, months)
    B = B[B.entry_time >= start].reset_index(drop=True)
    return tp2(B, bars, cal)


def check() -> None:
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    t0 = time.time()
    book = pd.read_parquet(C.TS_P / "intra5_cd_tp2_book.parquet")
    Rs, ps = stored()
    # [1] the reconstructed chain on the stored rows reproduces the stored book (history to 2026-11-05)
    rec = score_months(Rs, np.full(len(Rs), np.nan), pd.period_range("2026-06", "2026-11", freq="M"), np.ones(len(Rs), bool))
    w = Rs.m.isin(pd.period_range("2026-06", "2026-11", freq="M")).to_numpy()
    say(f"[1a] monthly models 2026-06..11 vs stored scores: max |diff| {np.nanmax(np.abs(rec[w] - ps[w])):.1e}")
    bb = bots_bars(pd.Timestamp("2026-11-26 08:01", tz="UTC"))
    B = tp2(select(Rs, ps, list(pd.period_range("2017-04", "2026-11", freq="M"))), bb, cal_mod.load_all())
    say(f"[1b] rows+scores -> selection -> TP2 vs stored book (all): {C.cmp(book, B, 'entry_time', 'r_tp2')}  ({time.time() - t0:.0f}s)")
    # [2] pseudo-forward: last month as new days on the research bars
    F = forward(C.PSEUDO_START, C.bars(C.HIST_END))
    say(f"[2] pseudo-forward 2026-10-06..11-05, stored vs runner: "
        f"{C.cmp(book[(book.entry_time >= C.PSEUDO_START) & (book.entry_time < C.HIST_END)], F, 'entry_time', 'r_tp2')}  ({time.time() - t0:.0f}s)")
    # [3] truncation
    c0 = pd.Timestamp("2026-10-19", tz="UTC")
    Z = forward(C.PSEUDO_START, C.bars(pd.Timestamp("2026-10-20", tz="UTC")))
    say(f"[3] bars cut 2026-10-20, trades before 10-19, full vs cut: {C.cmp(F[F.entry_time < c0], Z[Z.entry_time < c0], 'entry_time', 'r_tp2')}  ({time.time() - t0:.0f}s)")
    # [4] real new days the stored book covers (trading_senior's own bars after 2026-11-05)
    G = forward(C.HIST_END, bb)
    say(f"[4] 2026-11-06..11-25 on trading_senior's bars, stored vs runner: "
        f"{C.cmp(book[book.entry_time >= C.HIST_END], G, 'entry_time', 'r_tp2')}  ({time.time() - t0:.0f}s)")
    C.write_report("fwd_t_trend_check.txt", L)


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    elif sys.argv[1:2] == ["forward"]:
        os.makedirs(C.OUT, exist_ok=True)
        d = forward(C.HIST_END, C.bars(C.FWD_END, sys.argv[2] if len(sys.argv) > 2 else None))
        d.to_parquet(os.path.join(C.OUT, "t_trend_forward.parquet")); print(len(d), d.entry_time.max())
