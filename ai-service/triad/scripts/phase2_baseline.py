"""Phase 2: raw level setups on gold, net of FxPro Raw costs, no ML and no context filters.

Stops are k × H1 ATR(24), so they scale with volatility across 2016–2026; the report converts k
to today's dollars. Configs are chosen on TRAIN (2016–2022) only and then read once on VALID
(2023 → 2026-01-09). The lockbox is not touched.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr
from tsr.metrics import summary
from tsr.setups import level_events, make_orders

TRAIN_END = pd.Timestamp("2023-01-01", tz="UTC")
K_STYLE = {0.6: "scalp", 0.8: "scalp", 1.0: "scalp", 1.5: "intraday", 2.0: "intraday"}
TP_R = [1.0, 1.5, 2.0]
SCALP_TIME_STOP = 180
MIN_TRADES = 300

bars = load_bars("XAUUSD")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
ev = level_events(bars, lv)
recent = atr_h1[atr_h1.index >= atr_h1.index[-1] - pd.Timedelta(days=182)].median()
n_days_train = lv.loc[lv.index < TRAIN_END, "day"].nunique()
n_days_valid = lv.loc[lv.index >= TRAIN_END, "day"].nunique()

rows, all_trades = [], []
for arch, k, tp in itertools.product(["fade", "break"], K_STYLE, TP_R):
    style = K_STYLE[k]
    o = make_orders(bars, ev, arch, k * atr_h1, tp, SCALP_TIME_STOP if style == "scalp" else 0)
    t = simulate(bars, o, COST)
    t = t[t.filled].copy()
    t["arch"], t["k"], t["tp_r"], t["style"] = arch, k, tp, style
    # friction actually paid by each trade; edge_r = what the setup earns before any cost.
    # A no-edge (random) entry has edge_r ≈ 0 (checked in reports/phase1_random_sanity.md).
    spr_e = COST.effective_spread(bars["spread"].to_numpy()[t.entry_idx.to_numpy()])
    entry_slip = np.where(t.entry_type == "market", COST.slip_market, 0.0)
    exit_slip = np.select([t.reason.isin(["sl", "managed_stop"]), t.reason.isin(["time", "forced", "invalidation"])],
                          [COST.slip_stop, COST.slip_market], 0.0)
    friction = spr_e + entry_slip + exit_slip + 2 * COST.commission_per_unit_side
    t["cost_r"] = friction / t.risk
    t["edge_r"] = t.r + t.cost_r
    t["risk_usd"] = t.risk
    all_trades.append(t)
    for group, g in t.groupby("group"):
        for period, p in [("train", g[g.entry_time < TRAIN_END]), ("valid", g[g.entry_time >= TRAIN_END])]:
            s = summary(p)
            nd = n_days_train if period == "train" else n_days_valid
            e = p.edge_r
            rows.append({"group": group, "arch": arch, "style": style, "k": k, "tp_r": tp, "period": period,
                         **s.to_dict(), "per_day": s.trades / nd, "cost_r": p.cost_r.mean(),
                         "edge_r": e.mean(), "edge_t": e.mean() / e.std() * np.sqrt(len(e)) if len(e) > 1 else np.nan})

res = pd.DataFrame(rows)
tr = res[res.period == "train"].set_index(["group", "arch", "style", "k", "tp_r"])
va = res[res.period == "valid"].set_index(["group", "arch", "style", "k", "tp_r"])

# --- selection on train only
eligible = tr[tr.trades >= MIN_TRADES]
best = eligible.sort_values("avg_r", ascending=False).groupby(level=["group", "arch", "style"]).head(1)
robust = tr.groupby(level=["group", "arch", "style"])["avg_r"].agg(cells_pos=lambda x: (x > 0).mean(),
                                                                   cells_mean="mean")
sel = best[["trades", "per_day", "win_rate", "avg_r", "cost_r", "edge_r", "edge_t"]].add_prefix("tr_") \
    .join(va[["trades", "win_rate", "avg_r", "cost_r", "edge_r", "edge_t", "max_dd_r"]].add_prefix("va_")) \
    .join(robust).reset_index().sort_values("tr_avg_r", ascending=False)
edge_grid = res.set_index(["group", "arch", "style", "k", "tp_r", "period"])["edge_r"].unstack("period") \
    .groupby(level=["group", "arch", "style"]).mean()
edge_grid["valid_minus_train"] = edge_grid["valid"] - edge_grid["train"]

# --- yearly stability of the selected configs
yearly = []
trades = pd.concat(all_trades)
for _, r in sel.iterrows():
    t = trades[(trades.group == r.group) & (trades.arch == r.arch) & (trades.k == r.k) & (trades.tp_r == r.tp_r)]
    y = t.groupby(t.entry_time.dt.year)["r"].mean()
    yearly.append({"setup": f"{r.group}/{r.arch}/k{r.k}/tp{r.tp_r}", **{int(a): b for a, b in y.items()}})
yearly = pd.DataFrame(yearly).set_index("setup")

grid = tr["avg_r"].unstack(["k", "tp_r"])

md = [
    "# Phase 2: raw gold level setups (net of costs)\n",
    f"- Dev data only. TRAIN = 2016-01 → 2022-12 ({n_days_train} days), VALID = 2023-01 → 2026-01-09 ({n_days_valid} days).",
    f"- Stop = k × H1 ATR(24). Recent median H1 ATR = ${recent:.2f}, so today: " +
    ", ".join(f"k{k} ≈ ${k * recent:.1f} ({k * recent * 10:.0f} points)" for k in K_STYLE) + ".",
    f"- Scalp (k ≤ 1.0): {SCALP_TIME_STOP}-minute time stop. Intraday (k ≥ 1.5): held to 16:55 NY at most. "
    "Every trade is closed before the daily close.",
    "- FADE = resting limit at the level against the approach. BREAK = market entry after an M1 close through the level.",
    f"- Selection: best avg R per (level, type, style) on TRAIN with ≥{MIN_TRADES} trades, then read on VALID. "
    "`cells_pos` = share of that row's TRAIN grid cells with avg R > 0 (robustness).\n",
    "## Selected configs: train vs validation\n",
    sel.round(3).to_markdown(index=False),
    "\n## Gross edge before costs (edge_r), averaged over each row's grid\n",
    "edge_r ≈ 0 means the setup is no better than a random entry; > 0 means there is something "
    "for filters and management to work with.\n",
    edge_grid.round(3).to_markdown(),
    "\n## Yearly avg R (net) of the selected configs\n",
    yearly.round(3).to_markdown(),
    "\n## Full TRAIN grid: avg R by k × TP\n",
    grid.round(3).to_markdown(),
]
config.REPORTS.mkdir(exist_ok=True)
(config.REPORTS / "phase2_baseline.md").write_text("\n".join(md), encoding="utf-8")
res.to_csv(config.REPORTS / "phase2_baseline_grid.csv", index=False)
print("\n".join(md))
