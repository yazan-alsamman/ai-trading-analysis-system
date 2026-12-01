"""Reverse the worst-scored breaks at once, with a FIXED target (user idea, 2026-11-24). Rules fixed before running.

For a break the v1.2 model scores in its bottom X% (X = 2, 5, 10; percentiles of OOS 2019–22 scores), open the OPPOSITE
trade at the same moment (next bar open). Target = the break's own stop level (1.5 × H1 ATR away); stop = 1.5 × H1 ATR
on the other side (where a strong break's stop would be) → a 1 : 1 trade. Still closed before USD high news / 16:55 NY.
Compared with REV (same reversal, no target, held to news / 16:55).
Layer at 0.5R next to v1.2 (official book: apply_v12); dropped if opposite an open v1.2 position.
PASS: layer positive in OOS 2019–22 and VALID 2023–25 AND combined return ÷ max DD above v1.2's in both (Raw); Standard reported.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS, CostModel

from tsr.data import load_bars

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
STANDARD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
bars = load_bars("XAUUSD")
t, X = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
p, _ = pl.walk_forward(t, X)
ref = np.sort(p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)])
v12 = pl.apply_v12(t, p, ref, bars, RAW)
v12 = v12[v12.period != "train-only"]
t["pct"] = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
t = t[np.isfinite(p) & (t.period != "train-only")]


def curve(tr):
    out = {}
    for per, g in tr.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g.pnl.sum(), dd, g.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out


base = curve(v12)
ve, vx, vs = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
rows, verdict = [], {}
for X_ in (2, 5, 10):
    c = t[t.pct > 100 - X_].drop_duplicates(["entry_idx", "side"])
    for lab, tp in (("TP = break's stop (1:1)", 1.0), ("REV no TP (to news / 16:55)", np.nan)):
        o = pd.DataFrame({"ts": c.ts.to_numpy(), "side": -c.side.to_numpy(), "entry_type": "market",
                          "sl_dist": c.sl_dist.to_numpy(), "tp_r": tp, "force_exit_ts": c.force_exit_ts.to_numpy(),
                          "period": c.period.to_numpy()})
        for cl, cost in (("Raw", RAW), ("Standard", STANDARD)):
            r = simulate(bars, o, cost)
            r = r[r.filled].copy()
            ok = [not (vs[(ve <= e) & (vx >= e)] != sd).any() for e, sd in zip(r.entry_idx, r.side)]
            r = r[ok]
            r["pnl"] = 0.5 * r.r
            comb = curve(pd.concat([v12[["entry_time", "period", "pnl"]], r[["entry_time", "period", "pnl"]]]))
            name = f"bottom {X_}% — {lab}"
            for per in ("OOS 2019-22", "VALID 2023-26"):
                g = r[r.period == per]
                dly = g.groupby(g.entry_time.dt.normalize()).r.sum()
                dv = v12[v12.period == per].groupby(v12.entry_time.dt.normalize()).pnl.sum()
                corr = pd.concat([dv, g.groupby(g.entry_time.dt.normalize()).pnl.sum()], axis=1, sort=True).fillna(0).corr().iloc[0, 1]
                rows.append({"variant": name, "costs": cl, "period": per, "trades": len(g),
                             "per_week": len(g) / ({"OOS 2019-22": 4, "VALID 2023-26": 3}[per] * 52),
                             "win": (g.r > 0).mean(), "tp_hit": (g.reason == "tp").mean(), "sl_hit": (g.reason == "sl").mean(),
                             "avg_r": g.r.mean(), "day_t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)),
                             "corr_v1.2": corr, "v1.2_ret_dd": base[per][2], "combined_ret_dd": comb[per][2],
                             "combined_minus_v1.2_R": comb[per][0] - base[per][0]})
R = pd.DataFrame(rows)
for name in R.variant.unique():
    g = R[(R.variant == name) & (R.costs == "Raw")].set_index("period")
    verdict[name] = bool(((g.avg_r > 0) & (g.combined_ret_dd > g["v1.2_ret_dd"])).all())
md = ["# Reverse the worst breaks with a fixed 1:1 target (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      R.round(3).to_markdown(index=False), "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in verdict.items())]
(config.REPORTS / "rev_fixed_target.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
