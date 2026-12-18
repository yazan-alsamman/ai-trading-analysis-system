"""FORWARD runner piece for the ADAPT universe: trading_senior's RAW sources for new days (no models, no books).
  levels      - research/common/dump_levels_cands.py rows (v1.2 breaks, canonical columns)  -> LEVELS:break_*
  specs       - research/common/dump_triad_specs.py per bar (H1 ATR A, TRIAD forced exit)
  t_trend     - scripts/intra5_build.py rows (fwd_t_trend.build_rows)                       -> T_TREND:all
  t_swarm     - scripts/intra_f_h_build.py rows + families (sandbox copy, window = new days) -> T_SWARM:*
New days use stable sorts (fwd_common.stable_sorts). Outputs: D:/forward_sandbox/runs/<tag>/src_*.parquet.

    python research/forward/fwd_ts_sources.py check        (pseudo-forward 2026-10-06..11-05 vs the stored files)
    python research/forward/fwd_ts_sources.py forward OPEN-FORWARD
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "common")); sys.path.insert(0, os.path.join(HERE, "..", "trials"))
import fwd_common as C  # noqa: E402
import fwd_t_swarm as SW  # noqa: E402
import fwd_t_trend as TT  # noqa: E402
from canon import canonical  # noqa: E402
from run_t4 import COST as LV_COST  # noqa: E402
from tsr import calendar as cal_mod, config  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402
from tsr.pipeline import build_trades  # noqa: E402

DS = Path(C.ROOT) / "gold_ai" / "datasets" / "raw_cands"


def cal_lockbox(end):
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    return cal[cal.ts < end + pd.Timedelta(days=2)]


def build(b: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, tag: str) -> dict:
    run = SW.RUNS / tag; run.mkdir(parents=True, exist_ok=True)
    out = {}
    t0 = time.time()
    with C.stable_sorts():
        t, _ = canonical(*build_trades(b, cal_lockbox(end), LV_COST, 25.0))
    out["levels"] = t[pd.to_datetime(t["entry_time"], utc=True) >= start].reset_index(drop=True)
    print(f"  levels {len(out['levels'])} ({time.time() - t0:.0f}s)", flush=True)
    cal = cal_lockbox(end)
    lv = build_levels(b, 25.0); A = htf_atr(b, "1h", 24).to_numpy(); idx = b.index
    fe = day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()))
    nxt = next_news_utc(cal, idx + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~(nxt.notna() & (nxt < fe)), nxt)
    sp = pd.DataFrame({"A": A, "force_exit_ts": fe}, index=idx)
    out["specs"] = sp[sp.index >= start]
    with C.stable_sorts():
        R = TT.build_rows(b, cal_mod.load_all())
    out["t_trend"] = R[R.entry_time >= start].reset_index(drop=True)
    print(f"  t_trend {len(out['t_trend'])} ({time.time() - t0:.0f}s)", flush=True)
    D = SW.make_load(b)
    win = f'(idx >= pd.Timestamp("{start.isoformat()}")) & (idx < pd.Timestamp("{end.isoformat()}"))'
    with C.stable_sorts():
        SW.run_script("intra_f_h_build.py", [('(idx >= pd.Timestamp("2016-01-01", tz="UTC")) & (idx < pd.Timestamp("2026-11-27", tz="UTC"))', win)], D, run)
    out["t_swarm_rows"] = pd.read_parquet(run / "intra_f_h_rows.parquet")
    out["t_swarm_fam"] = pd.read_parquet(run / "intra_f_h_fam.parquet")
    print(f"  t_swarm {len(out['t_swarm_rows'])} ({time.time() - t0:.0f}s)", flush=True)
    for k, v in out.items():
        v.to_parquet(run / f"src_{k}.parquet")
    return out


def _multiset(a: pd.DataFrame, z: pd.DataFrame, keys: list, val: str) -> str:
    a = a.assign(_n=a.groupby(keys).cumcount()); z = z.assign(_n=z.groupby(keys).cumcount())
    m = a.merge(z, on=keys + ["_n"], how="outer", indicator=True, suffixes=("", "_2"))
    v = m["_merge"].value_counts().to_dict(); bth = m[m["_merge"] == "both"]
    d = np.abs(bth[val].astype(float) - bth[val + "_2"].astype(float))
    return f"{len(a)} vs {len(z)} | both {v.get('both', 0)} only-stored {v.get('left_only', 0)} only-new {v.get('right_only', 0)} | max |d{val}| {np.nanmax(d) if len(d) else 0:.1e}"


def check() -> None:
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    s0, e0 = C.PSEUDO_START, C.HIST_END
    out = build(C.bars(e0), s0, e0, "src_check")
    lv = pd.read_parquet(DS / "levels.parquet"); lv = lv[(pd.to_datetime(lv.entry_time, utc=True) >= s0)]
    say("levels raw: " + _multiset(lv, out["levels"], ["entry_time", "side", "group"], "r"))
    sp = pd.read_parquet(DS / "triad_bar_specs.parquet"); sp = sp[sp.index >= s0]
    j = sp.join(out["specs"], rsuffix="_n", how="outer")
    say(f"specs: rows {len(sp)} vs {len(out['specs'])} | max |dA| {np.nanmax(np.abs(j.A - j.A_n)):.1e} | force equal {(j.force_exit_ts == j.force_exit_ts_n).mean():.4f}")
    i5 = pd.read_parquet(C.TS_P / "intra5_rows.parquet"); i5 = i5[(i5.entry_time >= s0) & (i5.entry_time < e0)]
    say("T_TREND rows: " + _multiset(i5, out["t_trend"], ["entry_time", "side", "ctype"], "r"))
    hr = pd.read_parquet(C.TS_P / "intra_f_h_rows.parquet"); hr = hr[(hr.entry_time >= s0) & (hr.entry_time < e0)]
    say("T_SWARM rows: " + _multiset(hr, out["t_swarm_rows"], ["entry_time", "side"], "r_atr"))
    hf = pd.read_parquet(C.TS_P / "intra_f_h_fam.parquet")
    ti = pd.read_parquet(C.TS_P / "intra_f_h_rows.parquet")[["i", "entry_time"]].drop_duplicates("i")
    hf = hf.merge(ti, on="i"); hf = hf[(hf.entry_time >= s0) & (hf.entry_time < e0)]
    nf = out["t_swarm_fam"].merge(out["t_swarm_rows"][["i", "entry_time"]].drop_duplicates("i"), on="i")
    say("T_SWARM families: " + _multiset(hf.assign(one=1), nf.assign(one=1), ["entry_time", "family", "trig"], "one"))
    C.write_report("fwd_ts_sources_check.txt", L)


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    elif sys.argv[1:2] == ["forward"]:
        build(C.bars(C.FWD_END, sys.argv[2] if len(sys.argv) > 2 else None), C.HIST_END, C.FWD_END, "src_forward")
