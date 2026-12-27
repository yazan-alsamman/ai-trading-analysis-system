"""Monthly INTRA-F-6 FIX models for the live service (src/tsr/intraf.py). Writes models/intraf_live.pkl.

For month M: GOLD M1 for the last ~16 months (research data + MT5 terminal, read-only), honest $15 labels (FxPro Raw), the
Phase F rules (skip stop/ATR < 0.6, news ≤ 5 min), a C+D model per family trained on the 12 months before M (rows that exited
before M). Threshold: the previous 3 months, each scored by its own models trained on the 12 months before it, best family score
per (minute, side), 7 picks per trading day (exactly the research procedure, scripts/intra_f_stop.py F15).
usage: python scripts/intraf_train_live.py [--month 2026-12] [--research-only]
"""
import argparse
import pickle
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402
from tsr.data import clean, load_bars  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

OUT = config.ROOT / "models" / "intraf_live.pkl"
SEEDS = (0, 1, 2)


def get_bars(start: pd.Timestamp, research_only: bool) -> pd.DataFrame:
    if not research_only:
        from intra5_train_live import recent_bars          # read-only reuse (research data + extra file + MT5 terminal)
        return recent_bars(start)
    from factory_common import load                       # the exact bars every INTRA-F research run used
    b = load()["bars"]
    return b[b.index >= start]


def labelled(bars, cal):
    b = intra5.base(bars)
    F = intraf.families(bars, b)
    R = intraf.rows(bars, b, F, cal)
    R = intraf.add_consensus(R, intraf.old_moments(bars, config.DATA / "live" / "train_tmp"))     # arm F
    t = simulate(bars, pd.DataFrame({"ts": bars.index[R.i.to_numpy()], "side": R.side.to_numpy(), "entry_type": "market",
                                     "sl_dist": intraf.STOP, "force_exit_ts": R.force_exit}), GOLD_FXPRO_RAW)
    R["r"], R["filled"], R["entry_time"] = t.r.to_numpy(), t.filled.to_numpy(), t.entry_time
    R["exit_idx"] = t.exit_idx.to_numpy()
    R = R[R.filled & (R.force_exit <= bars.index[-1])].reset_index(drop=True)
    R["exit_time"] = bars.index[np.clip(R.exit_idx.to_numpy().astype(np.int64), 0, len(bars) - 1)]
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    return R, F


def fit(R, F, K):
    ms = K.start_time.tz_localize("UTC"); out, ntr = {}, {}
    Ra = R[R.allowed]
    for fam in intraf.FAMS:
        X = intraf.family_rows(Ra, F, fam)
        tr = (X.m >= K - 12) & (X.m < K) & (X.exit_time < ms)
        y = X.loc[tr, "r"].clip(-1.2, 4.0)
        out[fam] = [LGBMRegressor(**PARAMS, random_state=s).fit(X.loc[tr, intraf.FEAT], y) for s in SEEDS]
        ntr[fam] = int(tr.sum())
    return out, ntr


def build(month: pd.Period, research_only=False) -> dict:
    bars = get_bars((month - 16).start_time.tz_localize("UTC"), research_only)
    bars = bars[bars.index < month.start_time.tz_localize("UTC")]          # nothing from month M itself
    cal = cal_mod.load_all()
    R, F = labelled(bars, cal)
    prev, ndays = [], 0
    for K in (month - 3, month - 2, month - 1):
        mdl, _ = fit(R, F, K)
        S = intraf.best_scores(mdl, R[R.m == K], F)
        prev.append(S.score.to_numpy()); ndays += R.loc[R.m == K, "d"].nunique()
    prev = np.concatenate(prev)
    models, ntr = fit(R, F, month)
    return {"month": str(month), "kind": "intraf6fix", "models": models, "feat": intraf.FEAT, "fams": intraf.FAMS,
            "thr": intraf.threshold(prev, ndays), "train_rows": ntr, "prev_rows": len(prev), "prev_days": ndays,
            "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data_end": str(bars.index[-1])}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=None)
    ap.add_argument("--research-only", action="store_true", help="no MT5 (for parity checks on research data)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    M = pd.Period(a.month, "M") if a.month else pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M")
    art = build(M, a.research_only)
    with open(a.out, "wb") as f:
        pickle.dump(art, f)
    print({k: v for k, v in art.items() if k != "models"})
