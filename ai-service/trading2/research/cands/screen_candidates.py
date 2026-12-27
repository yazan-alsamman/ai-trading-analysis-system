"""Descriptive screen (NOT a trial): gross / net R of candidate families on gold, OLD 2017-23 vs RECENT 2024-26H1.

Geometry agreed with the user (2026-12-07), in H1 ATR(24) units = A:
  market entry at the next M1 open, SL 1A, half closed at +1.5R, the rest either
  V3:  TP 3R                     or
  VEOD: no TP, close at 16:55 NY;
  both: exit 5 min before the next USD high-importance release; no entry if that release is <= 5 min after the signal.
Families: the six TRIAD INTRA-F families (tsr.intraf.families, natural side = trigger) + REJECT (first touch of a level
that closes back on its side in the same bar, trade away from the level) + CONTROL (random allowed minutes, random side).
Both sides are reported ("nat" = the family's own direction, "opp" = the other one).

Run:  D:/trading_senior/.venv/Scripts/python.exe research/cands/screen_candidates.py
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from run_t4 import COST, CUT, ROOT, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.setups import level_events  # noqa: E402

ZERO = CostModel(commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0,
                 slip_market=0.0, slip_stop=0.0)
START = pd.Timestamp("2017-01-01", tz="UTC")
OUT = os.path.join(ROOT, "research/cands/out")


def reject_events(bars, b):
    c = bars.close.to_numpy()
    ev = level_events(bars, b["lv"])
    ev = ev[ev.kind.str.startswith("touch")]
    L, i = ev.level.to_numpy(), ev.i.to_numpy()
    back = np.where(ev.kind == "touch_from_below", c[i] < L, c[i] > L)
    ev = ev[back & b["okm"][i]]
    side = np.where(ev.kind == "touch_from_below", -1, 1)
    F = pd.DataFrame({"i": ev.i.to_numpy(), "trig": side, "family": "REJECT"})
    return F.drop_duplicates(["i"]).reset_index(drop=True)


def control_events(b, n, rng):
    pool = np.flatnonzero(b["okm"])
    i = np.sort(rng.choice(pool, size=n, replace=False))
    return pd.DataFrame({"i": i, "trig": rng.choice([1, -1], size=n), "family": "CONTROL"})


def orders(bars, b, cal, F):
    idx = bars.index
    i = F.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    fe = day_end_utc(b["day"][i])
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(sig_close)))
    force = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    base = pd.DataFrame({"ts": idx[i], "sl_dist": b["A"][i], "partial_r": 1.5, "partial_frac": 0.5,
                         "force_exit_ts": force, "family": F.family.to_numpy(), "trig": F.trig.to_numpy(), "i": i})
    base = base[~blocked & (i < len(idx) - 2) & (idx[i] >= START)].reset_index(drop=True)
    rows = []
    for rel, mult in (("nat", 1), ("opp", -1)):
        for var, tp in (("V3", 3.0), ("VEOD", np.nan)):
            o = base.copy()
            o["side"], o["rel"], o["var"], o["tp_r"] = o.trig * mult, rel, var, tp
            rows.append(o)
    return pd.concat(rows, ignore_index=True)


def summarize(t):
    t = t.copy()
    t["period"] = np.where(t.entry_time < pd.Timestamp("2024-01-01", tz="UTC"), "OLD 2017-23", "RECENT 2024-26H1")
    t["day"] = trading_day(t.entry_time)
    out = []
    for key, g in t.groupby(["family", "rel", "var", "period"]):
        d = g.groupby("day").r.sum()
        out.append(dict(zip(["family", "rel", "var", "period"], key),
                        n=len(g), per_day=len(g) / g.day.nunique(), gross=g.r0.mean(), net=g.r.mean(),
                        cost=(g.r0 - g.r).mean(), win=(g.r > 0).mean(), t_day=d.mean() / d.std() * np.sqrt(len(d))))
    return pd.DataFrame(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    F6 = intraf.families(bars, b)
    FR = reject_events(bars, b)
    n_ctrl = int(F6.groupby("family").size().median())
    FC = control_events(b, n_ctrl, np.random.default_rng(20261207))
    F = pd.concat([F6, FR, FC], ignore_index=True)
    print("candidates per family:\n", F.family.value_counts().to_string(), f"\n({time.time()-t0:.0f}s)", flush=True)
    o = orders(bars, b, cal, F)
    t = simulate(bars, o, COST)
    z = simulate(bars, o, ZERO)
    t["r0"] = z.r.to_numpy()
    t = t[t.filled].reset_index(drop=True)
    print(f"simulated {len(t):,} ({time.time()-t0:.0f}s)", flush=True)
    t[["family", "rel", "var", "i", "side", "entry_time", "exit_time", "reason", "r", "r0", "risk"]].to_parquet(
        f"{OUT}/screen_trades.parquet")
    S = summarize(t)
    S.to_csv(f"{OUT}/screen_summary.csv", index=False)
    # compact views
    lines = [f"=== candidate screen {pd.Timestamp.now()}  (descriptive, not a trial)"]
    for var in ("VEOD", "V3"):
        for rel in ("nat", "opp"):
            v = S[(S["var"] == var) & (S.rel == rel)].pivot(index="family", columns="period",
                                                             values=["per_day", "gross", "net", "win", "t_day"])
            lines += [f"\n--- {var} side={rel} ---", v.round(3).to_string()]
    yr = t[(t["var"] == "VEOD") & (t.rel == "nat")].groupby(["family", t.entry_time.dt.year]).r0.mean().unstack()
    lines += ["\n--- gross R by year, VEOD, natural side ---", yr.round(3).to_string()]
    yr = t[(t["var"] == "VEOD") & (t.rel == "nat")].groupby(["family", t.entry_time.dt.year]).r.mean().unstack()
    lines += ["\n--- net R by year, VEOD, natural side ---", yr.round(3).to_string()]
    cst = t[(t["var"] == "VEOD") & (t.rel == "nat")].assign(c=lambda x: x.r0 - x.r)
    lines += ["\n--- median risk ($) and mean cost (R) by year ---",
              cst.groupby(cst.entry_time.dt.year).agg(risk=("risk", "median"), cost_R=("c", "mean")).round(3).to_string()]
    txt = "\n".join(lines) + f"\n(total {time.time()-t0:.0f}s)"
    print(txt)
    open(f"{OUT}/screen_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
