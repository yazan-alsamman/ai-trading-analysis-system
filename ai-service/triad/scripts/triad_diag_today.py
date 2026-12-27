"""READ-ONLY diagnostic: why do TREND (INTRA-5) / SWARM (INTRA-F) give no signals today?

Writes nothing, sends nothing, trains nothing. Uses the live model files and the same MT5Feed + signals code as the services.
    .venv\\Scripts\\python.exe scripts\\triad_diag_today.py [--hours 24]
"""
import argparse
import pickle
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_intra5 as r5  # noqa: E402
import run_intraf as rf  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import intra5, intraf  # noqa: E402
from tsr.live.feed import MT5Feed  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    a = ap.parse_args()
    now = pd.Timestamp.now(tz="UTC")
    rf.MOM_DIR = Path(tempfile.mkdtemp(prefix="triad_diag_"))   # never touch the live SWARM oldsig files
    cal = cal_mod.load_all()
    print(f"now UTC {now:%Y-%m-%d %H:%M:%S} | calendar ends {cal.ts.max()}")

    for name, days, mod in (("INTRA-5", r5.WORK_DAYS, r5), ("INTRA-F", rf.WORK_DAYS, rf)):
        print(f"\n===== {name} =====")
        if not mod.MODEL.exists():
            print("model file missing:", mod.MODEL); continue
        with open(mod.MODEL, "rb") as f:
            art = pickle.load(f)
        print(f"model month {art['month']} thr {art['thr']:.4f} built {art.get('built_utc')} data_end {art.get('data_end')}")
        feed = MT5Feed(days=days)
        bars = feed.bars
        age = (now - (bars.index[-1] + pd.Timedelta(minutes=1))).total_seconds()
        print(f"bars {len(bars):,}  first {bars.index[0]}  last {bars.index[-1]}  age {age:.0f}s  "
              f"(span {(bars.index[-1] - bars.index[0]).days} d, wanted {days} d)")
        pos = np.flatnonzero(bars.index >= now - pd.Timedelta(hours=a.hours))
        if not len(pos):
            print("no bars in window"); continue
        b = intra5.base(bars)
        print(f"H1 ATR now {b['A'][-1]:.2f}  NaN ATR share in window {np.isnan(b['A'][pos]).mean():.2%}  "
              f"okm share {b['okm'][pos].mean():.2%}")
        if name == "INTRA-5":
            C = intra5.candidates(bars, b, start_i=int(pos.min()))
            C = C[C.i.isin(pos)]
            print(f"candidates {len(C)} (pullback {int((C.ctype == 0).sum())}, level {int((C.ctype == 1).sum())})")
            if C.empty:
                continue
            R = intra5.rows(bars, b, C, cal)
            R["score"] = intra5.predict(art.get("models", art.get("model")), R[intra5.FEAT])
            nan = R[intra5.FEAT].isna().mean()
            print("features mostly NaN:", dict(nan[nan > 0.5].round(2)) or "none")
            sc = R.score
        else:
            F = intraf.families(bars, b, start_i=int(pos.min()))
            F = F[F.i.isin(pos)]
            print("candidates by family:", F.groupby("family").size().to_dict() if "family" in F else len(F))
            if F.empty:
                continue
            R = intraf.rows(bars, b, F, cal)
            R = intraf.add_consensus(R, rf.moments_for(bars))
            S = intraf.best_scores(art["models"], R, F)
            sc = S["score"] if "score" in S else S.iloc[:, -1]
            nan = R[[c for c in intraf.FEAT if c in R]].isna().mean()
            print("features mostly NaN:", dict(nan[nan > 0.5].round(2)) or "none")
        q = sc.quantile([0.5, 0.9, 0.99]).round(4).to_dict()
        print(f"scores: n {len(sc)}  max {sc.max():.4f}  quantiles {q}  >= thr: {int((sc >= art['thr']).sum())}")
        feed.mt5.shutdown()


if __name__ == "__main__":
    main()
