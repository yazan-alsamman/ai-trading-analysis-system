"""Which way of DEFINING each ICT/SMC concept actually predicts the move it claims?

Uniform yardstick for every concept variant: trade the move the concept predicts, with a symmetric bracket —
stop 1×H1 ATR, target 1R, time exit 240 min (also 5 min before USD high news / 16:55 NY).
A random entry scores ≈ 0 before costs, so gross R measures the definition's information.
  BOS / CHoCH : market entry after the break bar closes, in the break direction
  SWEEP       : market entry after the sweep is confirmed (close back inside), against the sweep
  OB / FVG    : resting limit at the zone edge placed at the break bar close, valid 48 TF bars
Timeframes M5 / M15; swing strength n = 2, 3, 5. Periods: OOS 2019–22 and VALID 2023–26.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr
from tsr.smc import resample, structure_events, sweep_events, zones

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
START = pd.Timestamp("2019-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
day, mins = lv["day"].to_numpy(), lv["mins"].to_numpy()
TF_MIN = {"5min": 5, "15min": 15}


def to_m1(tf: pd.DataFrame, t: np.ndarray) -> np.ndarray:
    """M1 position of the last bar inside TF bar t (the decision is taken at its close)."""
    return bars.index.searchsorted(pd.DatetimeIndex(tf.close_time.to_numpy()[t]), side="left") - 1


def evaluate(si: np.ndarray, side: np.ndarray, entry_price=None, expiry=1) -> pd.DataFrame:
    ok = (si >= 0) & (si < len(bars) - 1) & np.isfinite(atr[np.clip(si, 0, len(bars) - 1)])
    si, side = si[ok], side[ok]
    if entry_price is not None:
        entry_price = entry_price[ok]
    keep = (mins[si] >= 30) & (mins[si] < 22 * 60)
    si, side = si[keep], side[keep]
    o = pd.DataFrame({"ts": bars.index[si], "side": side.astype(int),
                      "entry_type": "market" if entry_price is None else "limit",
                      "entry_price": np.nan if entry_price is None else entry_price[keep],
                      "expiry_bars": expiry, "sl_dist": atr[si], "tp_r": 1.0, "time_stop_bars": 240,
                      "force_exit_ts": day_end_utc(day[si])})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, o, cost)
    t = t[t.filled & (t.entry_time >= START)].copy()
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    slip = np.where(t.entry_type == "market", cost.slip_market, 0.0) + np.where(t.reason == "sl", cost.slip_stop, 0.0)
    t["gross_r"] = t.r + (spr + slip + 2 * cost.commission_per_unit_side) / t.risk
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    return t


rows = []


def record(concept: str, variant: str, tfname: str, n: int, t: pd.DataFrame):
    for per, g in t.groupby("period"):
        rows.append({"concept": concept, "variant": variant, "tf": tfname, "n": n, "period": per, "events": len(g),
                     "per_day": len(g) / (1040 if per.startswith("OOS") else 790), "tp_hit": (g.reason == "tp").mean(),
                     "gross_r": g.gross_r.mean(), "net_r": g.r.mean(),
                     "t_gross": g.gross_r.mean() / g.gross_r.std(ddof=1) * np.sqrt(len(g))})


for tfname in ("5min", "15min"):
    tf = resample(bars, tfname)
    for n in (2, 3, 5):
        # structure: BOS / CHoCH by close or wick, with/without displacement
        for mode, disp in itertools.product(["close", "wick"], [0.0, 1.0]):
            ev = structure_events(tf, n, mode, disp)
            for kind in ("BOS", "CHoCH"):
                e = ev[ev.kind == kind]
                t = evaluate(to_m1(tf, e.t.to_numpy()), e.side.to_numpy())
                record(kind, f"{mode}{' +disp1ATR' if disp else ''}", tfname, n, t)
            # zones after displacement breaks only (ICT: OB/FVG come from displacement)
            if disp > 0 and mode == "close":
                for zname, body in (("OB", False), ("OB", True), ("FVG", False)):
                    z = zones(tf, ev, zname, use_body=body)
                    for kind in ("BOS", "CHoCH"):
                        zz = z[z.kind.str.endswith(kind)]
                        t = evaluate(to_m1(tf, zz.t.to_numpy()), zz.side.to_numpy(), zz.entry_price.to_numpy(),
                                     expiry=48 * TF_MIN[tfname])
                        record(f"{zname}{'(body)' if body else ''} after {kind}", "limit at zone edge", tfname, n, t)
        # sweeps
        for reclaim, (lo_p, hi_p), eq in itertools.product([0, 3], [(0.0, 9.0), (0.1, 1.0)], [None, 0.15]):
            ev = sweep_events(tf, n, reclaim=reclaim, min_pen=lo_p, max_pen=hi_p, equal_tol=eq)
            if ev.empty:
                continue
            t = evaluate(to_m1(tf, ev.t.to_numpy()), ev.side.to_numpy())
            v = (f"{'same-bar' if reclaim == 0 else f'reclaim≤{reclaim}'}; pen {lo_p}-{hi_p} ATR"
                 f"{'; equal highs/lows' if eq else ''}")
            record("SWEEP", v, tfname, n, t)
        print(tfname, n, "done", flush=True)

res = pd.DataFrame(rows)
w = res.pivot_table(index=["concept", "variant", "tf", "n"], columns="period", sort=False,
                    values=["events", "per_day", "tp_hit", "gross_r", "net_r", "t_gross"])
w.columns = [f"{a} {b}" for a, b in w.columns]
w["both_gross_pos"] = (w["gross_r OOS 2019-22"] > 0) & (w["gross_r VALID 2023-26"] > 0)
w["min_gross"] = w[["gross_r OOS 2019-22", "gross_r VALID 2023-26"]].min(axis=1)
best = w.sort_values("min_gross", ascending=False)
summary = res.groupby(["concept", "period"]).agg(variants=("gross_r", "size"), mean_gross=("gross_r", "mean"),
                                                best_gross=("gross_r", "max"),
                                                share_pos=("gross_r", lambda x: (x > 0).mean())).unstack("period")
md = ["# ICT/SMC definitions: what actually follows each concept (gold)\n",
      "Symmetric bracket: stop 1×H1 ATR, target 1R, ≤240 min. Random ≈ 0 gross. Net = after FxPro Raw costs.\n",
      "## By concept (across all definitions)\n", summary.round(3).to_markdown(),
      "\n## Top 25 definitions by the WORSE of the two periods' gross edge\n", best.head(25).round(3).to_markdown(),
      "\n## All definitions\n", w.round(3).to_markdown()]
(config.REPORTS / "smc_definitions.md").write_text("\n".join(md), encoding="utf-8")
res.to_csv(config.REPORTS / "smc_definitions.csv", index=False)
print("\n".join(md[:6]))
