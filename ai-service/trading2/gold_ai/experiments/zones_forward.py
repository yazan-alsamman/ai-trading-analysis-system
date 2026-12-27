"""LOCKED zones v2 engine on gold: the monthly forward run (owner decision 2026-12-12). Spec: gold_ai/plans/ZONES_V2_LOCKED.md.

Every run first checks that the spec and every code/config file it depends on are byte-identical to the lock
(gold_ai/plans/ZONES_V2_LOCK.json). If anything changed, it refuses to run: a changed engine is a new engine.

What it does, the same way every month:
  1. builds all v2 trades from the M1 data available,
  2. for each month: trains LightGBM on the trades of the 6 months before it (closed before it starts), predicts it,
     takes trades with pred > 0.1 and the H1 trend in the trade's direction, at most 3 open,
  3. writes the month-by-month table with a health flag, and the trade list,
  4. trains the model for the NEXT month on the last 6 months and saves it (gold_ai/models/).

Health flag per month (simple, decided before any forward data):
  OK      - otherwise
  WARN    - the last 6 months together lose (R per trade < 0)
  REVIEW  - the drawdown from the best point since 2024 is deeper than 72R (1.5 x the 48R seen in 2024-2026/11)

Run (data up to 2026-11-05, reproduces the backtest):   python -m gold_ai.experiments.zones_forward
Run with new data (needs the owner's go-ahead to use the FORWARD key): python -m gold_ai.experiments.zones_forward --forward OPEN-FORWARD
Make the lock (once):                                     python -m gold_ai.experiments.zones_forward --make-lock
"""
from __future__ import annotations

import argparse
import json
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import freeze, log_run, sha256_file, verify
from ..settings import PKG, REPORTS, ROOT
from .zones_build import CONFIGS, KEY, build
from .zones_model import PARAMS, ROUNDS, features, take
from .zones_trend import slope_at

SPEC = PKG / "plans" / "ZONES_V2_LOCKED.md"
LOCK = PKG / "plans" / "ZONES_V2_LOCK.json"
MODELS = PKG / "models"
CODE = ["gold_ai/experiments/zones_forward.py", "gold_ai/experiments/zones_build.py",
        "gold_ai/experiments/zones_model.py", "gold_ai/experiments/zones_trend.py", "gold_ai/data/bars.py",
        "gold_ai/data/calendar.py", "gold_ai/labeling/sampler.py", "gold_ai/periods.py", "gold_ai/settings.py",
        "gold_ai/config/costs.yaml", "gold_ai/config/news.yaml", "gold_ai/config/periods.yaml"]
W, THR, START = 6, 0.1, "2024-01"
WARN_R, REVIEW_DD = 0.0, -72.0


def fingerprints() -> dict:
    return {p: sha256_file(ROOT / p) for p in CODE}


def make_lock() -> None:
    if LOCK.exists():
        raise FileExistsError(f"{LOCK} exists: the lock is never rewritten; a changed engine needs a new version")
    LOCK.write_text(json.dumps({"engine": "zones_v2_gold", "locked": "2026-12-12", "files": fingerprints()}, indent=1),
                    encoding="utf-8")
    print("lock written; spec frozen:", freeze(SPEC)[:12], "| lock frozen:", freeze(LOCK)[:12])


def check_lock() -> None:
    verify(SPEC)
    verify(LOCK)
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    bad = [p for p, h in fingerprints().items() if want.get(p) != h]
    if bad:
        raise RuntimeError(f"locked engine changed, refusing to run: {bad}")


def month_start_ns(M: pd.Period) -> int:
    return pd.Timestamp(M.start_time).tz_localize("America/New_York").tz_convert("UTC").value


def run(through: str, key: str) -> None:
    t0 = time.time()
    check_lock()
    b = prepare_bars(load_m1(through=through, key=key, purpose="ZONES v2 LOCKED: monthly forward run"))
    tr, b = build(CONFIGS["v2"], "GOLD", bars=b)
    tr = tr.sort_values("j").reset_index(drop=True)
    X = features(tr, b)
    y = tr["r"].clip(-1.2, 5.0)
    tr["month"] = pd.to_datetime(tr["tday"]).dt.to_period("M")
    tr["exit_ns"] = b.index.as_unit("ns").asi8[tr["xi"].to_numpy()]
    p = pd.Series(np.nan, index=tr.index)
    months = sorted(tr["month"].unique())
    for M in months:
        if M < months[0] + W:
            continue
        trm = (tr["month"] >= M - W) & (tr["month"] < M) & (tr["exit_ns"] < month_start_ns(M))
        tem = tr["month"] == M
        if trm.sum() < 500 or not tem.any():
            continue
        p[tem] = lgb.train(PARAMS, lgb.Dataset(X[trm], y[trm]), ROUNDS).predict(X[tem])
    tr["pred"] = p
    h1 = b["close"].resample("1h").last().dropna()
    tr["slope_h1"] = slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"])
    tr["keep"] = take(tr, ((tr["pred"] > THR) & (tr["side"] * tr["slope_h1"] > 0)).to_numpy())

    k = tr[tr["keep"] & (tr["month"] >= pd.Period(START))].copy()
    k["exit_time"] = b.index[k["xi"].to_numpy()]
    mo = k.groupby("month").agg(trades=("r", "size"), R=("r", "sum"), R_trade=("r", "mean"),
                                win_rate=("r", lambda x: (x > 0).mean()))
    mo = mo.reindex(pd.period_range(START, months[-1], freq="M"), fill_value=0)
    mo["cum_R"] = mo["R"].cumsum()
    mo["drawdown"] = mo["cum_R"] - mo["cum_R"].cummax().clip(lower=0)
    n6, r6 = mo["trades"].rolling(6, min_periods=6).sum(), mo["R"].rolling(6, min_periods=6).sum()
    mo["R_trade_6m"] = r6 / n6
    mo["health"] = np.where(mo["drawdown"] < REVIEW_DD, "REVIEW", np.where(mo["R_trade_6m"] < WARN_R, "WARN", "OK"))

    nxt = months[-1] + 1
    data_end = b.index[-1].value
    trm = (tr["month"] >= nxt - W) & (tr["month"] < nxt) & (tr["exit_ns"] <= data_end)
    MODELS.mkdir(parents=True, exist_ok=True)
    lgb.train(PARAMS, lgb.Dataset(X[trm], y[trm]), ROUNDS).save_model(str(MODELS / f"zones_v2_for_{nxt}.txt"))

    lines = [f"ZONES v2 LOCKED, data through {b.index[-1]:%Y-%m-%d %H:%M} UTC ({through}), {len(tr)} candidate trades",
             f"Since {START}: {len(k)} trades, {k['r'].sum():+.1f}R, {k['r'].mean():+.3f}R per trade, "
             f"win rate {(k['r'] > 0).mean():.0%}", "", mo.round(3).to_string(), "",
             f"Latest health: {mo['health'].iloc[-1]}. Model for {nxt} saved: gold_ai/models/zones_v2_for_{nxt}.txt"]
    txt = "\n".join(lines)
    (REPORTS / "zones_v2_forward.txt").write_text(txt, encoding="utf-8")
    k[["t_dec", "exit_time", "side", "kind", "fill", "stop", "tgt", "exit_px", "why", "r", "pred"]].to_csv(
        REPORTS / "zones_v2_forward_trades.csv", index=False)
    log_run("ZONES_V2_LOCKED_forward", "ok", through=through, trades=int(len(k)), total_R=float(k["r"].sum()),
            last_month=str(months[-1]), health=str(mo["health"].iloc[-1]), seconds=round(time.time() - t0))
    print(txt)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-lock", action="store_true")
    ap.add_argument("--forward", metavar="KEY", help="the FORWARD key, only with the owner's go-ahead")
    a = ap.parse_args()
    if a.make_lock:
        make_lock()
    elif a.forward:
        run("FORWARD", a.forward)
    else:
        run("SEMI_HOLDOUT", KEY)
