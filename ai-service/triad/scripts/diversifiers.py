"""Did the ideas LEAST correlated with v1.2 make money when v1.2 lost? (user question 2026-11-26; description only, no gate)

Books 2019-01 → 2025-12 (dev data, walk-forward, Raw costs, each idea at 1R per trade, v1.2 with its own 1R/2R weights):
  v1.2       the validated book                     COMPRESS  NR7 / narrow week / vol-contraction breakouts (layer_overlap.py)
  REV5       v1.2's bottom-5% breaks reversed        SWING     gold Donchian 20-day breakout, long only, hold 15 days, stop 2 D1 ATR
  NQ         Nasdaq 100 with the v1.2 method, own model, top 2% (1R)
  ASIA       Asia-range rule (model_asia_rule.py)
Monthly PnL: correlation with v1.2; in v1.2's LOSING months: what each idea made; in v1.2's 3 deepest drawdowns: what each made.
"""
import io
import sys
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.pipeline import apply_v12, build_trades, walk_forward
from tsr.portfolio import run_portfolio
from tsr.swing import day_closes, donchian_regime

sys.path.insert(0, str(config.ROOT / "scripts") if hasattr(config, "ROOT") else "scripts")
with redirect_stdout(io.StringIO()):
    import layer_overlap as LO          # builds v1.2, REV5, COMPRESS books
    sys.argv = [sys.argv[0]]
    import model_asia_rule as AR        # Asia rule trades
START, END = pd.Timestamp("2019-01-01", tz="UTC"), pd.Timestamp("2026-01-01", tz="UTC")


def monthly(ts, pnl):
    s = pd.Series(np.asarray(pnl, float), index=pd.DatetimeIndex(ts))
    s = s[(s.index >= START) & (s.index < END)]
    return s.groupby(s.index.tz_convert(None).to_period("M")).sum()


def daily(ts, pnl):
    s = pd.Series(np.asarray(pnl, float), index=pd.DatetimeIndex(ts))
    s = s[(s.index >= START) & (s.index < END)]
    return s.groupby(s.index.tz_convert(None).normalize()).sum()


B = {"v1.2": (LO.v12.entry_time, LO.v12.pnl), "REV5": (LO.rev.entry_time, LO.rev.pnl),
     "COMPRESS": (LO.comp.entry_time, LO.comp.pnl)}
# SWING
gb = LO.bars
d = day_closes(gb, build_levels(gb, round_step=25.0))
sw = simulate(gb, donchian_regime(d, 20, 15, 2.0, "none", False), LO.cost)
sw = apply_swap(sw[sw.filled], -6.3, 1.6).assign(p_raw=0.0, period="x")
sw = run_portfolio(sw, gb, LO.cost, 3, "any")
B["SWING"] = (sw.entry_time, sw.r)
# NQ
cal = cal_mod.load()
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
tn, Xn = build_trades(nq, cal, ni["cost"], ni["round_step"], k=1.5)
pn, _ = walk_forward(tn, Xn)
dn = apply_v12(tn, pn, pn[(tn.period == "OOS 2019-22").to_numpy() & np.isfinite(pn)], nq, ni["cost"], top=2.0, top2x=0.0)
B["NQ"] = (dn.entry_time, dn.r)
# ASIA rule
ok = AR.rule & np.isfinite(AR.r)
B["ASIA"] = (AR.idx[AR.dec[ok]], AR.r[ok])

M = pd.concat({k: monthly(*v) for k, v in B.items()}, axis=1).fillna(0)
Dd = pd.concat({k: daily(*v) for k, v in B.items()}, axis=1).fillna(0)
v = M["v1.2"]
lose = v < 0
rows = []
for k in M.columns:
    if k == "v1.2":
        continue
    x = M[k]
    rows.append({"idea": k, "R per year": x.sum() / 7, "monthly corr with v1.2": x.corr(v), "daily corr": Dd[k].corr(Dd["v1.2"]),
                 f"in v1.2 losing months ({lose.sum()}): idea total R": x[lose].sum(),
                 "share of those months idea > 0": (x[lose] > 0).mean(),
                 "idea avg R/month when v1.2 loses": x[lose].mean(), "idea avg R/month when v1.2 wins": x[~lose].mean()})
T = pd.DataFrame(rows)

# v1.2's 3 deepest drawdowns (daily equity, non-overlapping)
eq = Dd["v1.2"].cumsum()
peak = eq.cummax()
ep = (eq == peak).cumsum()                     # a new episode starts at every new equity high
dd = eq - peak
worst = dd.groupby(ep).min().nsmallest(3)
dd_rows = []
for e in worst.index:
    seg = dd[ep == e]
    start, trough = seg.index[0], seg.idxmin()
    w = (Dd.index > start) & (Dd.index <= trough)
    dd_rows.append({"from": start.date(), "to": trough.date(), **{k: Dd.loc[w, k].sum() for k in Dd.columns}})
DD = pd.DataFrame(dd_rows)
md = [__doc__.replace("\n", "  \n"), "## Per idea\n", T.round(3).to_markdown(index=False),
      "\n## v1.2's 3 deepest drawdowns — R made by each book in that window\n", DD.round(1).to_markdown(index=False),
      "\n## Monthly R (v1.2 losing months)\n", M[lose].round(1).to_markdown()]
(config.REPORTS / "diversifiers.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:5]))
print("losing months shown in reports/diversifiers.md")
