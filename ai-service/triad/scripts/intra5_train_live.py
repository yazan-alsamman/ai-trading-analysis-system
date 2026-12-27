"""Monthly INTRA-5 model for the live bridge (src/tsr/intra5.py). Writes models/intra5_live.pkl.

For month M: rows from the last ~16 months of GOLD M1 (local research data + the MT5 terminal for recent bars, read-only),
honest labels (FxPro Raw), C+D model for M (3 R-regressions) trained on the 12 months before M; the threshold comes from the previous 3 months,
each scored by its own model trained on the 12 months before it (exactly the research procedure).
usage: python scripts/intra5_train_live.py [--month 2026-12]
"""
import argparse
import pickle
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import calendar as cal_mod
from tsr import config, intra5
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW
from tsr.data import clean, load_bars
from tsr.pipeline import PARAMS

OUT = config.ROOT / "models" / "intra5_live.pkl"
SEEDS = (0, 1, 2)


def recent_bars(start: pd.Timestamp) -> pd.DataFrame:
    parts = [load_bars("XAUUSD", start=str(start.date()), allow_lockbox=True)]
    extra = config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet"
    if extra.exists():
        parts.append(pd.read_parquet(extra))
    try:
        from tsr import mt5feed
        m = mt5feed.connect()
        try:
            last = max(p.index[-1] for p in parts if len(p))
            # fetch_m1 walks month starts, so the window must contain one (start ≥ 40 days back)
            df = mt5feed.fetch_m1(m, "GOLD", str((last - pd.Timedelta(days=40)).replace(day=1).date()),
                                  str((datetime.now(timezone.utc) + pd.Timedelta(days=1)).date()))
            if len(df):
                parts.append(df.iloc[:-1])                     # drop the forming bar
        finally:
            m.shutdown()
    except Exception as e:  # noqa: BLE001
        print("MT5 not used:", e)
    cols = ["open", "high", "low", "close", "tick_volume", "spread"]
    b = pd.concat([p[cols] for p in parts]).sort_index()
    b = b[~b.index.duplicated(keep="last")]
    return clean(b[b.index >= start], "XAUUSD")


def build(month: pd.Period) -> dict:
    start = (month - 16).start_time.tz_localize("UTC")
    bars = recent_bars(start)
    cal = cal_mod.load_all()
    b = intra5.base(bars)
    R = intra5.rows(bars, b, intra5.candidates(bars, b), cal)
    o = pd.DataFrame({"ts": bars.index[R.i.to_numpy()], "side": R.side.to_numpy(), "entry_type": "market",
                      "sl_dist": R.sl_dist.to_numpy(), "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": R.force_exit})
    t = simulate(bars, o, GOLD_FXPRO_RAW)
    R["r"], R["filled"], R["entry_time"] = t.r.to_numpy(), t.filled.to_numpy(), t.entry_time
    R = R[R.filled & (R.force_exit <= bars.index[-1])].reset_index(drop=True)      # labels must be complete
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date

    def fit(K):
        """C+D (reports/intra5_cd.md): 3 LightGBM regressions on net R clipped to [-1.2, 4], seeds 0/1/2."""
        tr = (R.m >= K - 12) & (R.m < K)
        y = R.loc[tr, "r"].clip(-1.2, 4.0)
        return [LGBMRegressor(**PARAMS, random_state=s).fit(R.loc[tr, intra5.FEAT], y) for s in SEEDS], int(tr.sum())

    prev, ndays = [], 0
    for K in (month - 3, month - 2, month - 1):
        mdls, _ = fit(K)
        te = R.m == K
        prev.append(intra5.predict(mdls, R.loc[te, intra5.FEAT])); ndays += R.loc[te, "d"].nunique()
    prev = np.concatenate(prev)
    models, ntr = fit(month)
    thr = intra5.threshold(prev, ndays)
    art = {"month": str(month), "kind": "regens3", "models": models, "feat": intra5.FEAT, "thr": thr, "train_rows": ntr,
           "prev_rows": len(prev), "prev_days": ndays, "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "data_end": str(bars.index[-1])}
    return art


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=None)
    a = ap.parse_args()
    M = pd.Period(a.month, "M") if a.month else pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M")
    art = build(M)
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "wb") as f:
        pickle.dump(art, f)
    print({k: v for k, v in art.items() if k not in ("model", "models")})
    sys.exit(0)
