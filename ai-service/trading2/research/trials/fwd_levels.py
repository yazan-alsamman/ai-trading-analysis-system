"""FORWARD runners, stage 2: the LEVELS engine (trial 12 P1 book) regenerated on any bars, without editing run_t12.

Same code as run_t12.p1_book: v1.2 level breaks (build_trades), yearly classifier (Y/C, trained on trades closed
before each year), monthly 95/98% thresholds from the previous 12 months' scores, portfolio max 3 open.
Only END changes (run_t12 has it written in). tsr and the trading_senior data are read, never written.

    D:/trading_senior/.venv/Scripts/python.exe research/trials/fwd_levels.py check
        1) research code with END = 2026-11-05 22:00 must reproduce out/t12_engine_trades.parquet (src P1)
        2) pseudo-forward: the last month (2026-10-06..11-05) built as new days, vs the saved P1 trades
        3) truncation: bars cut at 2026-10-20 give the same new trades before 2026-10-19
    D:/trading_senior/.venv/Scripts/python.exe research/trials/fwd_levels.py forward OPEN-FORWARD
        appends the sealed FORWARD CSV (only with the owner's go-ahead) and writes out/fwd_levels_P1.parquet
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd

sys.argv = [a for a in sys.argv if a != "--check"]          # run_t12 reads --check at import
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_t11 as T11  # noqa: E402
import run_t12 as T12  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars, normalize, read_mt5_csv  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
FWD_CSV = os.path.join(ROOT, "data", "GOLD_M1_202611060100_202612112359.csv")
FWD_SHA = "b8a8004f2347da1ac7af9687484bee0c6fe27cf5fc4440e3d1d594d29a733465"
OUT = os.path.join(HERE, "out")


def p1(end: pd.Timestamp, forward_key: str | None = None) -> pd.DataFrame:
    full = load_bars("XAUUSD", allow_lockbox=True)
    if forward_key is not None:
        if forward_key != "OPEN-FORWARD":
            raise PermissionError("FORWARD opens only with the owner's go-ahead")
        if hashlib.sha256(open(FWD_CSV, "rb").read()).hexdigest() != FWD_SHA:
            raise RuntimeError("FORWARD CSV fingerprint changed")
        f = normalize(read_mt5_csv(FWD_CSV), "XAUUSD")
        f = f[f.index > full.index.max()]
        full = pd.concat([full, f[full.columns]])
    full = full[full.index < end]
    T12.END = end; T11.END = end
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < end + pd.Timedelta(days=2)]
    return T12.p1_book(full, cal)


MODEL_END = pd.Timestamp("2026-11-05 22:00", tz="UTC")     # the research state (history end, 17:00 New York)


def _bars(end: pd.Timestamp, forward_key: str | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    full = load_bars("XAUUSD", allow_lockbox=True)
    if forward_key is not None:
        if forward_key != "OPEN-FORWARD":
            raise PermissionError("FORWARD opens only with the owner's go-ahead")
        if hashlib.sha256(open(FWD_CSV, "rb").read()).hexdigest() != FWD_SHA:
            raise RuntimeError("FORWARD CSV fingerprint changed")
        f = normalize(read_mt5_csv(FWD_CSV), "XAUUSD")
        full = pd.concat([full, f[f.index > full.index.max()][full.columns]])
    full = full[full.index < end]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < end + pd.Timedelta(days=2)]
    return full, cal


def _stable_build(bars, cal):
    """build_trades with every pandas sort stable. tsr.pipeline sorts the level-break events with the default
    quicksort: when two levels break in the same minute, which row gets which level depends on the length of the
    whole history, so a longer history reshuffles old features (and the yearly models). New days are therefore built
    with a stable sort (row order = level order) and the history stays exactly as the research built it."""
    orig = pd.DataFrame.sort_values
    def stable(self, *a, **k):
        k.setdefault("kind", "mergesort")
        return orig(self, *a, **k)
    pd.DataFrame.sort_values = stable
    try:
        return T12.build_trades(bars, cal, T12.COST, 25.0)
    finally:
        pd.DataFrame.sort_values = orig


def forward_p1(hist_end: pd.Timestamp, bars_end: pd.Timestamp, forward_key: str | None = None) -> pd.DataFrame:
    """P1 trades entered from hist_end on. The yearly model and the scores of the history are the research's
    (bars through MODEL_END); new trades are built on bars through bars_end, scored by the model of their year,
    weighted by the 95/98% thresholds of the previous 12 months' scores, and booked (max 3 open)."""
    from lightgbm import LGBMClassifier
    from tsr.pipeline import PARAMS
    hb, hc = _bars(MODEL_END, None)
    th, Xh = T12.build_trades(hb, hc, T12.COST, 25.0)
    T11.END = MODEL_END
    ph = T11.score(th, Xh, "Y", "C")
    fb, fc = _bars(bars_end, forward_key)
    tf, Xf = _stable_build(fb, fc)
    new = (tf.entry_time >= hist_end).to_numpy()
    tn, Xn = tf[new].reset_index(drop=True), Xf[new].reset_index(drop=True)
    pn = np.full(len(tn), np.nan)
    for Y in sorted(set(tn.entry_time.dt.year)):
        s = pd.Timestamp(f"{Y}-01-01", tz="UTC")
        tr = ((th.entry_time < s) & (th.exit_time < s)).to_numpy()
        te = (tn.entry_time.dt.year == Y).to_numpy()
        pn[te] = LGBMClassifier(**PARAMS).fit(Xh[tr], (th.r[tr] > 0).astype(int)).predict_proba(Xn[te])[:, 1]
    keep_h = (th.entry_time < hist_end).to_numpy()
    et = pd.concat([th.entry_time[keep_h], tn.entry_time], ignore_index=True)
    pall = np.r_[ph[keep_h], pn]
    w = np.zeros(len(tn))
    for M in sorted(set(tn.entry_time.dt.tz_localize(None).dt.to_period("M"))):
        s = pd.Timestamp(M.start_time, tz="UTC"); e = s + pd.DateOffset(months=1)
        ref = pall[((et >= s - pd.DateOffset(months=12)) & (et < s)).to_numpy()]; ref = ref[np.isfinite(ref)]
        m = ((tn.entry_time >= s) & (tn.entry_time < e)).to_numpy()
        t5, t2 = np.quantile(ref, 0.95), np.quantile(ref, 0.98)
        w[m] = np.select([pn[m] >= t2, pn[m] >= t5], [2.0, 1.0], 0.0)
    d = T12.book(tn, pn, w, fb)
    d["exit_time"] = fb.index[d.exit_idx.to_numpy()]; d["src"] = "P1"
    return d[["src", "entry_time", "exit_time", "side", "r", "w", "pnl", "entry_idx"]]


def cmp(a: pd.DataFrame, z: pd.DataFrame) -> str:
    k = ["entry_time", "side"]
    a = a.assign(n=a.groupby(k).cumcount()); z = z.assign(n=z.groupby(k).cumcount())
    m = a.merge(z, on=k + ["n"], how="outer", indicator=True, suffixes=("", "_2"))
    b = m[m["_merge"] == "both"]
    v = m["_merge"].value_counts().to_dict()
    return (f"{len(a)} vs {len(z)} | both {v.get('both', 0)} only-1st {v.get('left_only', 0)} only-2nd {v.get('right_only', 0)}"
            f" | max |dr| {np.abs(b.r - b.r_2).max():.1e} max |dw| {np.abs(b.w - b.w_2).max():.1e}"
            f" | sum pnl {a.pnl.sum():+.2f} vs {z.pnl.sum():+.2f}")


def check() -> None:
    L = []
    say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    t0 = time.time()
    ref = pd.read_parquet(os.path.join(OUT, "t12_engine_trades.parquet")); ref = ref[ref.src == "P1"]
    say(f"[1] research code, END 2026-11-05 22:00 vs saved t12 P1: {cmp(ref, p1(MODEL_END))}  ({time.time() - t0:.0f}s)")
    h0 = pd.Timestamp("2026-10-05 21:00", tz="UTC")                       # 17:00 New York (summer time)
    F = forward_p1(h0, MODEL_END)
    say(f"[2] pseudo-forward, new days 2026-10-06..11-05, saved P1 vs runner: {cmp(ref[ref.entry_time >= h0], F)}"
        f"  ({time.time() - t0:.0f}s)")
    C = forward_p1(h0, pd.Timestamp("2026-10-20 00:00", tz="UTC"))
    c0 = pd.Timestamp("2026-10-19", tz="UTC")
    say(f"[3] bars cut 2026-10-20, new trades before 2026-10-19, full vs cut: {cmp(F[F.entry_time < c0], C[C.entry_time < c0])}"
        f"  ({time.time() - t0:.0f}s)")
    open(os.path.join(ROOT, "gold_ai", "reports", "fwd_levels_check.txt"), "w", encoding="utf-8").write("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    elif sys.argv[1:2] == ["forward"]:
        d = forward_p1(MODEL_END, pd.Timestamp("2026-12-12 00:00", tz="UTC"), sys.argv[2] if len(sys.argv) > 2 else None)
        d.to_parquet(os.path.join(OUT, "fwd_levels_P1.parquet"))
        print(len(d), d.entry_time.max())
