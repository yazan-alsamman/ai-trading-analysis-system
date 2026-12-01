"""INTRA-5 C+D: smaller stop (and target) on the SAME entries (reports/intra5_stop_check.md). Rule FIXED before running (2026-11-28).

User question: a smaller stop would let INTRA-5 run on a smaller account (0.01-lot minimum). Does it hurt?

Same selected entries as the live C+D book (scripts/intra5_mgmt.py selection), market entry, 16:55 NY / news exit, FxPro Raw.
Each trade risks the same money, so R per trade, daily R, return ÷ max DD and daily Sharpe compare like for like.

Variants (stop × H1 ATR / target in R):
- S1.0/TP2 (live);
- S0.75/TP2 (target 1.5 ATR); S0.75/TP2.67 (target stays 2 ATR);
- S0.5/TP2 (target 1 ATR = "reduce both"); S0.5/TP4 (target stays 2 ATR).

A smaller stop is ACCEPTABLE only if, versus S1.0/TP2:
- ret/DD ≥ AND Sharpe ≥ in BOTH 2024-01 → end and 2025-01 → end;
- 2017–23 R per trade is not lower by more than 0.02.
Also reported: the minimum account for a 0.01 lot at 0.125% (2026 stop median / q90).
Note: the model was trained on 1-ATR labels; a model retrained for a smaller stop could pick differently (not tested here).
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
R = pd.read_parquet(P / "intra5_rows.parquet")
p = np.load(P / "intra5_scores_regens.npy")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
B = R[sel].assign(s=p[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx").reset_index(drop=True)
assert (idx[B.entry_idx.to_numpy()] == pd.DatetimeIndex(B.entry_time)).all()
sig_i = B.entry_idx.to_numpy() - 1
cal = cal_mod.load_all()
fe = day_end_utc(D["day"][sig_i])
nxt = next_news_utc(cal, idx[sig_i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
VAR = {"S1.0/TP2 (live)": (1.0, 2.0), "S0.75/TP2": (0.75, 2.0), "S0.75/TP2.67": (0.75, 2.0 / 0.75),
       "S0.5/TP2": (0.5, 2.0), "S0.5/TP4": (0.5, 4.0)}
ALLD = pd.Index(sorted(R.d.unique()))
WIN = (("2017-23", "2017-04-01", "2023-12-31"), ("2024-26", "2024-01-01", "2026-12-31"), ("2025-26", "2025-01-01", "2026-12-31"))
rows = []; yrs = {}
for name, (k, tp) in VAR.items():
    o = pd.DataFrame({"ts": idx[sig_i], "side": B.side.to_numpy(), "entry_type": "market", "sl_dist": k * B.risk.to_numpy(),
                      "tp_r": tp, "force_exit_ts": fe})
    t = simulate(bars, o, COST)
    r = pd.Series(t.r.to_numpy(), index=B.index)
    yrs[name] = r.groupby(B.entry_time.dt.year).mean()
    for w, lo, hi in WIN:
        m = (B.d >= pd.Timestamp(lo).date()) & (B.d <= pd.Timestamp(hi).date())
        dd_ = ALLD[(ALLD >= pd.Timestamp(lo).date()) & (ALLD <= pd.Timestamp(hi).date())]
        day = r[m].groupby(B.d[m]).sum().reindex(dd_, fill_value=0.0)
        eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
        rows.append({"variant": name, "window": w, "R/trade": r[m].mean(), "t": r[m].mean() / (r[m].std() / np.sqrt(m.sum())),
                     "win%": 100 * (r[m] > 0).mean(), "totR": day.sum(), "maxDD R": mdd, "ret/DD": day.sum() / abs(mdd),
                     "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "worst day R": day.min()})
    print(name, "done", flush=True)
T = pd.DataFrame(rows)
ref = T[T.variant == "S1.0/TP2 (live)"].set_index("window")
gate = []
for name in list(VAR)[1:]:
    g = T[T.variant == name].set_index("window")
    ok = all(g.loc[w, "ret/DD"] >= ref.loc[w, "ret/DD"] and g.loc[w, "Sharpe(d)"] >= ref.loc[w, "Sharpe(d)"] for w in ("2024-26", "2025-26"))
    ok &= g.loc["2017-23", "R/trade"] >= ref.loc["2017-23", "R/trade"] - 0.02
    gate.append({"variant": name, "acceptable": "YES" if ok else "NO"})
s26 = B.risk[B.entry_time.dt.year == 2026]
acct = pd.DataFrame([{"stop × ATR": k, "2026 stop $ median": k * s26.median(), "q90": k * s26.quantile(.9),
                      "min account @0.125% (median)": k * s26.median() / 0.00125, "(q90)": k * s26.quantile(.9) / 0.00125}
                     for k in (1.0, 0.75, 0.5)])
md = [__doc__.replace("\n", "  \n"), T.round(3).to_markdown(index=False), "\n## Gate\n", pd.DataFrame(gate).to_markdown(index=False),
      "\n## R per trade by year\n", pd.DataFrame(yrs).round(3).to_markdown(), "\n## Minimum account (0.01 lot = 1 oz)\n",
      acct.round({"2026 stop $ median": 0, "q90": 0, "min account @0.125% (median)": -2, "(q90)": -2}).to_markdown(index=False)]
(config.REPORTS / "intra5_stop_check.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[1:]))
