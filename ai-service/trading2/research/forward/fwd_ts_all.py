"""FORWARD runners, trading_senior side, one command (run with D:/trading_senior/.venv/Scripts/python.exe).

    python research/forward/fwd_ts_all.py pseudo                 (new days 2026-10-06..11-05, history frozen to 10-05)
    python research/forward/fwd_ts_all.py forward OPEN-FORWARD   (new days 2026-11-06..12-11; needs the owner's key and,
                                                                  first, fwd_fx_signals.py forward OPEN-FORWARD)
Writes D:/forward_sandbox/runs/<mode>/:
  ts_levels_p1.parquet   LEVELS P1 trades entered in the new days        (research/trials/fwd_levels.forward_p1)
  ts_t_levels.parquet    T_LEVELS (newinfo1 BASE) new-day trades           (fwd_t_levels.forward)
  ts_t_trend.parquet     T_TREND TP2 new-day trades                        (fwd_t_trend.forward)
  ts_t_swarm.parquet     T_SWARM ARM F book, full rebuild to the data end  (fwd_t_swarm.arm_f)
  src_*.parquet          raw sources for the ADAPT universe                (fwd_ts_sources.build)
"""
from __future__ import annotations

import os
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "common"))
import fwd_common as C  # noqa: E402
import fwd_levels as FL  # noqa: E402
import fwd_t_levels as TL  # noqa: E402
import fwd_t_swarm as SW  # noqa: E402
import fwd_t_trend as TT  # noqa: E402
import fwd_ts_sources as SRC  # noqa: E402

MODES = {"pseudo": (C.PSEUDO_START, C.HIST_END), "forward": (C.HIST_END, C.FWD_END)}


def main(mode: str, key: str | None) -> None:
    start, end = MODES[mode]
    if mode == "forward" and key != "OPEN-FORWARD":
        raise PermissionError("FORWARD opens only with the owner's go-ahead")
    key = key if mode == "forward" else None
    out = SW.RUNS / mode; out.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); say = lambda s: print(f"[{mode}] {s} ({time.time() - t0:.0f}s)", flush=True)   # noqa: E731
    b = C.bars(end, key)
    say(f"bars to {b.index.max()}")
    lv = FL.forward_p1(start, end, key); lv.to_parquet(out / "ts_levels_p1.parquet"); say(f"LEVELS P1 {len(lv)}")
    tl = TL.forward(start, end, key); tl.to_parquet(out / "ts_t_levels.parquet"); say(f"T_LEVELS {len(tl)}")
    tt = TT.forward(start, b); tt.to_parquet(out / "ts_t_trend.parquet"); say(f"T_TREND {len(tt)}")
    sig = (SW.RUNS / "signals_forward" / "intra_fx_sig_fxpro.parquet") if mode == "forward" else (C.TS_P / "intra_fx_sig_fxpro.parquet")
    if not sig.exists():
        raise FileNotFoundError(f"{sig}: run fwd_fx_signals.py forward first (ai-service venv)")
    sw = SW.arm_f(b, end, f"{mode}_armf", sig); sw.to_parquet(out / "ts_t_swarm.parquet"); say(f"T_SWARM ARM F {len(sw)}")
    SRC.build(b, start, end, mode); say("raw sources")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
