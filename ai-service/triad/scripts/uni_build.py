"""UNI-1 stage 1 (research_v3/experiments/registered/UNI-1.md): all candidates of the six TRIAD families, 2016-02 -> 2026-11-05,
both sides per candidate minute, shared + family features, and net-R labels with a 4-hour maximum hold.
Research only; the live stack is not touched.

Families (same definitions as the live code, src/tsr/intraf.py): PULLBACK, LEVEL (v1.2 first close-through breaks = the
events of LEVELS, TREND-LEVEL and SWARM-LEVEL), DAYEXT, COMPRESS, IMPULSE, PREVBAR.
Label templates (market entry at the next M1 open, real FxPro Raw costs, conservative SL-first intrabar rule):
  stop = sk x H1 ATR, target = tm x stop (none = no target), exit at the earliest of entry + 4 h, 16:55 NY, 5 min before the
  next USD high-impact release. No entry if that release is <= 5 min away.
Writes data/processed/uni_rows.parquet (one row per minute x side) and uni_fam.parquet (minute -> family, trigger side).
"""
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402

P = config.DATA / "processed"
END = pd.Timestamp("2026-11-06", tz="UTC")          # consensus signals end 2026-11-05 22:00
MAXH = pd.Timedelta(hours=4)
TEMPLATES = {"S05_T1": (0.5, 1.0), "S10_T05": (1.0, 0.5), "S10_T1": (1.0, 1.0), "S10_T2": (1.0, 2.0),
             "S10_N": (1.0, np.nan), "S15_T1": (1.5, 1.0)}
GROUPS = ["lab", "strat", "levels", "six"]


def main():
    t0 = time.time()
    D = load(); bars = D["bars"]; bars = bars[bars.index < END + pd.Timedelta(hours=6)]; idx = bars.index
    b = intra5.base(bars); cal = cal_mod.load_all(); A = b["A"]
    F = intraf.families(bars, b)
    F = F[idx[F.i.to_numpy()] < END - pd.Timedelta(minutes=1)].reset_index(drop=True)
    C = intra5.candidates(bars, b); L = C[C.ctype == 1].drop_duplicates(["i", "trig"])[["i", "trig", "lgroup", "bbefore"]]
    F = F.merge(L, on=["i", "trig"], how="left")
    print("families", F.family.value_counts().to_dict(), f"{time.time() - t0:.0f}s", flush=True)

    R = intraf.rows(bars, b, F, cal)
    i = R.i.to_numpy(); s = R.side.to_numpy(); c = bars.close.to_numpy(); h = bars.high.to_numpy(); lo = bars.low.to_numpy()
    print("rows", len(R), f"{time.time() - t0:.0f}s", flush=True)

    # extra shared features (all causal, known at the signal close)
    Ai = A[i]
    for k in (5, 15, 60):
        R[f"m{k}_a"] = s * (c[i] - c[np.maximum(i - k, 0)]) / Ai
    H60 = pd.Series(h).shift(1).rolling(60).max().to_numpy(); L60 = pd.Series(lo).shift(1).rolling(60).min().to_numpy()
    R["hl60_a"] = (H60[i] - L60[i]) / Ai
    m5, atr5 = intraf._m5(bars)
    k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8, (idx[i] + pd.Timedelta(minutes=1)).asi8, side="right") - 1
    rng5 = (m5.high - m5.low).to_numpy()[k5]; body5 = (m5.close - m5.open).to_numpy()[k5]
    R["m5bar_rng"] = rng5 / atr5.shift(1).to_numpy()[k5]; R["m5bar_body"] = s * body5 / np.maximum(rng5, 1e-9)
    ny = idx[i].tz_convert("America/New_York")
    R["session"] = np.where((ny.hour >= 18) | (ny.hour < 3), 0, np.where(ny.hour < 8, 1, 2))
    R["dow"] = ny.weekday
    R["A"] = Ai

    # consensus of the user's old strategies (arm F features), 30 min up to the signal close
    S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
    par = S.family.unique()
    tab = open(config.REPORTS / "intra_fx_step1.md", encoding="utf-8").read()
    ok_f = [f for f in par if f"| {f} " in tab and "feed parity < 70%" not in tab.split(f"| {f} ")[1].split("\n")[0]]
    S = S[S.family.isin(ok_f)]
    sig_t = R.sig_close.dt.as_unit("ns").astype("int64").to_numpy()
    for g in GROUPS:
        cnt = {}
        for sd in (1.0, -1.0):
            tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
            cnt[sd] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
        R[f"same_{g}"] = np.where(s > 0, cnt[1.0], cnt[-1.0]); R[f"opp_{g}"] = np.where(s > 0, cnt[-1.0], cnt[1.0])
    print("features", f"{time.time() - t0:.0f}s", flush=True)

    # labels: 4-hour maximum hold
    fe = pd.DatetimeIndex(R.force_exit)
    cap = pd.DatetimeIndex(R.sig_close) + MAXH
    R["force4h"] = fe.where(fe < cap, cap)
    for nm, (sk, tm) in TEMPLATES.items():
        o = pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": sk * Ai, "tp_r": tm,
                          "force_exit_ts": R.force4h})
        t = simulate(bars, o, COST)
        R[f"r_{nm}"] = t.r.to_numpy().astype("float32"); R[f"x_{nm}"] = t.exit_idx.to_numpy().astype("int64")
        R[f"ok_{nm}"] = t.filled.to_numpy()
        print("label", nm, f"mean {np.nanmean(t.r):.3f}", f"{time.time() - t0:.0f}s", flush=True)
    R["entry_idx"] = i + 1
    R["entry_time"] = idx[np.minimum(i + 1, len(idx) - 1)]
    R = R[(R.entry_time < END) & np.isfinite(Ai)].reset_index(drop=True)
    R.drop(columns=["force_exit"]).to_parquet(P / "uni_rows.parquet")
    F.to_parquet(P / "uni_fam.parquet")
    print("saved", len(R), "rows", f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
