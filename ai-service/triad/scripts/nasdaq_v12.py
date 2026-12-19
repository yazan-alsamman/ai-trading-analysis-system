"""Nasdaq 100 (FxPro #USNDAQ100) — go/no-go cost check, direction screen, then the v1.2 pipeline.

1) Spread vs H1 ATR by year (gold ≈ 1–2% recently; silver / FX / BTC that failed were 10–27%).
2) Direction screen of the v1.2 event pool (all level breaks) and the gold-model / own-model picks.
3) v1.2 rules: stop 1.5×H1 ATR, no TP, 5 min before USD high news / 16:55 NY; top 5% (top 2% at 2×); ≤3 positions.
Walk-forward; OOS 2019–22 and VALID 2023–26. The Nasdaq lockbox (2026-01-10 →) is untouched.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import build_from_driver, load_bars
from tsr.excursion import scan, summarize
from tsr.levels import htf_atr
from tsr.pipeline import apply_v12, build_trades, period_stats, score_with, walk_forward

DAYS = {"OOS 2019-22": 1040, "VALID 2023-26": 790}
cal = cal_mod.load()
print(build_from_driver("NAS100", "#USNDAQ100"), flush=True)
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
a = htf_atr(nq, "1h", 24)
reg = pd.DataFrame({"price": nq.close.groupby(nq.index.year).median(), "spread": nq.spread.groupby(nq.index.year).median(),
                    "h1_atr": a.groupby(a.index.year).median()})
reg["spread_vs_atr_%"] = 100 * reg.spread / reg.h1_atr

gold = load_bars("XAUUSD")
gi = INSTRUMENTS["XAUUSD"]
tg, Xg = build_trades(gold, cal, gi["cost"], gi["round_step"], k=1.5)
pg, models_g = walk_forward(tg, Xg)
ref_gold = pg[(tg.period == "OOS 2019-22").to_numpy()]

t, X = build_trades(nq, cal, cost, ni["round_step"], k=1.5)
spr = cost.effective_spread(nq.spread.to_numpy()[t.entry_idx.to_numpy()])
t["cost_r"] = spr / t.risk
oos = (t.period == "OOS 2019-22").to_numpy()
p_tr = score_with(models_g, t, X)
p_own, _ = walk_forward(t, X)

# direction screen
atr = a.to_numpy()
rng_ = np.random.default_rng(1)
mins_ok = t.period != "train-only"
rows = []
pools = {"all level breaks": np.ones(len(t), bool)}
for nm, p in (("gold model top 5%", p_tr), ("own model top 5%", p_own)):
    thr = np.nanquantile(p[oos], 0.95)
    pools[nm] = np.nan_to_num(p, nan=-1) >= thr
for nm, m in pools.items():
    for per in ("OOS 2019-22", "VALID 2023-26"):
        mm = m & (t.period == per).to_numpy()
        si, side = t.sig_i.to_numpy()[mm], t.side.to_numpy()[mm]
        s = summarize(scan(nq, si + 1, side, atr[si], max_bars=1440))
        rows.append({"pool": nm, "period": per, "n": s["n"], "+0.5_before_-0.5": s["+0.5_before_-0.5"],
                     "+1_before_-1": s["+1_before_-1"], "drift_240m": s["drift_240m"], "t_240m": s["t_240m"]})
screen = pd.DataFrame(rows).pivot_table(index="pool", columns="period", values=["n", "+0.5_before_-0.5", "+1_before_-1",
                                                                                 "drift_240m", "t_240m"], sort=False)
screen.columns = [f"{x} {y}" for x, y in screen.columns]

res = []
for nm, (p, ref) in {"gold model": (p_tr, ref_gold), "Nasdaq own model": (p_own, p_own[oos])}.items():
    d = apply_v12(t, p, ref, nq, cost)
    for per, r in period_stats(d[d.period != "train-only"], DAYS).iterrows():
        res.append({"model": nm, "period": per, **r.to_dict()})
raw = t[t.period != "train-only"].groupby("period").agg(breaks=("r", "size"), avg_r=("r", "mean"), cost_r=("cost_r", "mean"))
raw["gross_r"] = raw.avg_r + raw.cost_r
res = pd.DataFrame(res).pivot_table(index="model", columns="period", values=["trades", "per_day", "R_per_risk", "total_R",
                                                                            "max_dd_R", "flat_avg_r", "t_flat"], sort=False)
res.columns = [f"{x} {y}" for x, y in res.columns]
md = ["# Nasdaq 100 under the v1.2 method\n", "## 1) Cost vs movement by year\n", reg.round(2).to_markdown(),
      "\n## 2) Direction screen (random ≈ 0.50; gold v1.2 picks ≈ 0.55)\n", screen.round(3).to_markdown(),
      "\n## 3) All breaks, no model\n", raw.round(3).to_markdown(),
      "\n## 4) v1.2 rules (top 5%, top 2% at 2×, ≤3 positions)\n", res.round(3).to_markdown()]
(config.REPORTS / "nasdaq_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
