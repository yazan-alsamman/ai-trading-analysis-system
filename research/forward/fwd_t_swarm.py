"""FORWARD runner: TRIAD's T_SWARM brain for 2026+ (trading_senior INTRA-F-X "ARM F" book), without editing its code.

Chain, run from the sandbox copies (D:/forward_sandbox/trading_senior/scripts) with source replacements only for
the bars, the dates and the output folder (as intra_fx_step3.py itself does to intra_fx_armf.py):
  intra_f_e_build.py + intra_f_a3e_build.py (rows from 2024-01, $15 stop) -> intra_f_e2.py merge (first two
  statements) -> intra_f_stop.py F15 labels + news block -> intra_fx_armf.py with the step-3 window
  (scored 2025-01 -> last month, traded 2026-01 -> last month, rows before END).
The old project's signal moments (intra_fx_sig_fxpro.parquet) come from a separate run (fwd_fx_signals.py).
Every file is written to a run folder under D:/forward_sandbox/runs/<tag>; trading_senior's data is only read.

    python research/forward/fwd_t_swarm.py check
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fwd_common as C  # noqa: E402
SB = Path("D:/forward_sandbox/trading_senior/scripts")
sys.path.insert(0, str(SB))
import factory_common as FC  # noqa: E402  (sandbox copy; only STD and the derived arrays are used)
from tsr import calendar as cal_mod, config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402

RUNS = Path("D:/forward_sandbox/runs")
LOAD_LINE = "from factory_common import load  # noqa: E402"


def make_load(bars: pd.DataFrame) -> dict:
    """factory_common.load() for the given bars (same derived arrays)."""
    idx = bars.index
    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    mins = lv["mins"].to_numpy()
    end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
    ok = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
    return dict(bars=bars, idx=idx, day=lv["day"].to_numpy(), mins=mins, A=A, end_i=end_i, ok=ok,
                o=bars.open.to_numpy(), h=bars.high.to_numpy(), l=bars.low.to_numpy(), c=bars.close.to_numpy(),
                spr=FC.STD.effective_spread(bars["spread"]))


def run_script(name: str, reps: list, D: dict, run: Path) -> dict:
    src = (SB / name).read_text(encoding="utf-8")
    if "config.REPORTS" in src:
        src = src.replace("config.REPORTS", "P")
    reps = [(LOAD_LINE, ""), ('P = config.DATA / "processed"', "P = __RUN__")] + reps
    for a, b in reps:
        assert a in src, (name, a)
        src = src.replace(a, b)
    g = {"__name__": "__main__", "load": lambda: D, "__RUN__": run}
    cwd = os.getcwd(); os.chdir(SB.parent)
    try:
        exec(compile(src, f"sandbox:{name}", "exec"), g)
    finally:
        os.chdir(cwd)
    return g


def stop_labels(D: dict, run: Path) -> None:
    """intra_f_stop.py label block, F15 only (the variant ARM F reads), + the news block."""
    R0 = pd.read_parquet(run / "intra_f_e2m_rows.parquet")
    bars = D["bars"]; idx = bars.index
    i = R0.i.to_numpy(); s = R0.side.to_numpy()
    cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    news_block = np.asarray(nxt.notna() & (nxt <= idx[i] + pd.Timedelta(minutes=1)))
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"i": i, "side": s, "news_block": news_block})
    t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": np.full(len(R0), 15.0),
                                     "force_exit_ts": fe}), COST)
    out["r_F15"] = t.r.to_numpy(); out["x_F15"] = t.exit_idx.to_numpy()
    out.to_parquet(run / "intra_f_stop_labels.parquet")


def arm_f(bars: pd.DataFrame, end: pd.Timestamp, tag: str, signals: Path) -> pd.DataFrame:
    run = RUNS / tag
    run.mkdir(parents=True, exist_ok=True)
    for f in ("v12_daily_R.parquet", "intra5_cd_tp2_book.parquet"):          # read by the evaluation part only
        shutil.copy(C.TS_P / f, run / f)
    for f in ("intra_fx_overlap_baseline.csv", "intra_fx_step1.md"):
        shutil.copy(config.REPORTS / f, run / f)
    shutil.copy(signals, run / "intra_fx_sig_fxpro.parquet")
    D = make_load(bars)
    win = f'(idx < pd.Timestamp("{end.isoformat()}"))'
    old_win = '(idx < pd.Timestamp("2026-11-27", tz="UTC"))'
    t0 = time.time()
    run_script("intra_f_e_build.py", [(old_win, win)], D, run); print(f"  e rows ({time.time() - t0:.0f}s)", flush=True)
    run_script("intra_f_a3e_build.py", [(old_win, win)], D, run); print(f"  a3e rows ({time.time() - t0:.0f}s)", flush=True)
    Re, Fe = pd.read_parquet(run / "intra_f_e_rows.parquet"), pd.read_parquet(run / "intra_f_e_fam.parquet")
    Ra, Fa = pd.read_parquet(run / "intra_f_a3e_rows.parquet"), pd.read_parquet(run / "intra_f_a3e_fam.parquet")
    Fa = Fa[Fa.family == "PREVBAR"]; Ra = Ra[Ra.i.isin(set(Fa.i))]                     # intra_f_e2.py, lines 9-14
    cols = [c for c in Re.columns if c in Ra.columns]
    pd.concat([Re[cols], Ra[cols]]).drop_duplicates(["i", "side"]).reset_index(drop=True).to_parquet(run / "intra_f_e2m_rows.parquet")
    pd.concat([Fe, Fa]).drop_duplicates(["i", "family", "trig"]).reset_index(drop=True).to_parquet(run / "intra_f_e2m_fam.parquet")
    stop_labels(D, run); print(f"  stop labels ({time.time() - t0:.0f}s)", flush=True)
    last = (end - pd.Timedelta(minutes=1)).tz_convert(None).to_period("M")
    reps = [('SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M")',
             f'SCORED = pd.period_range("2025-01", "{last}", freq="M"); TRADED = pd.period_range("2026-01", "{last}", freq="M")'),
            ('(R0.entry_time < "2026-01-01")', f'(R0.entry_time < pd.Timestamp("{end.isoformat()}"))'),
            ('("intra_fx_step3_pool.parquet" if "2026-11" in str(SCORED[-1]) else "intra_fx_armf_pool.parquet")', '"armf_pool.parquet"'),
            ('("intra_fx_step3_books.parquet" if "2026-11" in str(SCORED[-1]) else "intra_fx_armf_books.parquet")', '"armf_books.parquet"')]
    run_script("intra_fx_armf.py", reps, D, run); print(f"  arm F ({time.time() - t0:.0f}s)", flush=True)
    b = pd.read_parquet(run / "armf_books.parquet")
    return b[b.book.str.startswith("ARM F")].reset_index(drop=True)


def check() -> None:
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    t0 = time.time()
    saved = pd.read_parquet(C.TS_P / "intra_fx_step3_books.parquet"); saved = saved[saved.book.str.startswith("ARM F")]
    sig = C.TS_P / "intra_fx_sig_fxpro.parquet"
    A = arm_f(C.bars(C.HIST_END), C.HIST_END, "check_full", sig)
    say(f"[1] full rebuild to 2026-11-05 vs stored ARM F book: {C.cmp(saved, A, 'entry_time', 'r')}  ({time.time() - t0:.0f}s)")
    cut = pd.Timestamp("2026-10-06", tz="UTC"); c0 = pd.Timestamp("2026-10-05", tz="UTC")
    Z = arm_f(C.bars(cut), cut, "check_cut", sig)
    say(f"[2] bars cut 2026-10-06, trades before 10-05, full vs cut: {C.cmp(A[A.entry_time < c0], Z[Z.entry_time < c0], 'entry_time', 'r')}"
        f"  ({time.time() - t0:.0f}s)")
    C.write_report("fwd_t_swarm_check.txt", L)


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
