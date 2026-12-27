"""BURST SCALP quick check (reports/burst_scalp_check.md). Rule FIXED before running (2026-11-28).

User idea: no forecasting; every time price explodes (or snaps back hard), open a quick scalp and grab a small profit.
Question: are the few minutes after a burst NOT random? (On a random walk, a small target wins often but the bigger stop
makes the net = −cost.)

Burst:
- an M1 bar whose range ≥ k × the median range of the previous 60 M1 bars, k ∈ {3, 5}, between 02:00 and 16:50 NY;
- burst direction = sign(close − open);
- 3-min cool-down.

Trades (entry: market at the next M1 open, as a robot would do on the bar close):
- CONT (with the burst) and REV (against it);
- target T = t × burst range, t ∈ {0.25, 0.5}; stop S = 1 × burst range;
- time exit after 5 minutes; also the hard exits at 16:55 NY and 5 min before USD high-impact news;
- FxPro Raw costs, honest R = net ÷ S (`tsr.backtest.simulate`).

Also reported: the win rate vs the break-even win rate, and the GROSS R (before costs).

GO if any (k, t, CONT/REV) cell has net R > 0 in BOTH 2017–23 and 2024-01 → end, with t ≥ 2.5 over 2017 → end. Otherwise STOP.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index
o, h, l, c, mins, day = D["o"], D["h"], D["l"], D["c"], D["mins"], D["day"]
rng_ = h - l
med = pd.Series(rng_).shift(1).rolling(60, min_periods=40).median().to_numpy()
win = (mins >= 480) & (mins < 1370)
cal = cal_mod.load_all()
spr = np.asarray(COST.effective_spread(bars["spread"]))
rows = []
for k in (3, 5):
    with np.errstate(invalid="ignore"):
        cand = np.flatnonzero(win & (rng_ >= k * med) & (c != o) & (med > 0))
    keep, last = [], -10 ** 9
    for i in cand:
        if i - last >= 3:
            keep.append(i); last = i
    i = np.array(keep); i = i[i < len(c) - 7]
    d = np.sign(c[i] - o[i]).astype(int)
    ts = idx[i]
    fe = day_end_utc(day[i])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    for tgt in (0.25, 0.5):
        for mode, side in (("CONT", d), ("REV", -d)):
            od = pd.DataFrame({"ts": ts, "side": side, "entry_type": "market", "sl_dist": rng_[i], "tp_r": tgt,
                               "time_stop_bars": 5, "force_exit_ts": fe})
            t = simulate(bars, od, COST)
            f = t.filled.to_numpy()
            r = t.r.to_numpy()[f]
            ei = t.entry_idx.to_numpy()[f].astype(int)
            cost_r = (spr[ei] + 2 * COST.commission_per_unit_side + 2 * COST.slip_market) / rng_[i][f]
            yr = ts[f].year
            for per, m in (("2017-23", (yr >= 2017) & (yr <= 2023)), ("2024-26", yr >= 2024), ("2017→", yr >= 2017)):
                rr = r[m]
                rows.append({"k": k, "target": tgt, "mode": mode, "period": per, "trades": len(rr),
                             "trades/day": len(rr) / max(len(np.unique(day[i][f][m])), 1),
                             "win%": 100 * (rr > 0).mean(), "BE win% (gross)": 100 * 1 / (1 + tgt),
                             "gross R": (rr + cost_r[m]).mean(), "cost R": cost_r[m].mean(), "net R": rr.mean(),
                             "t": rr.mean() / (rr.std() / np.sqrt(len(rr)))})
T = pd.DataFrame(rows)
verdict = "STOP"
for (k, tg, mode), g in T.groupby(["k", "target", "mode"]):
    g = g.set_index("period")
    if g.loc["2017-23", "net R"] > 0 and g.loc["2024-26", "net R"] > 0 and g.loc["2017→", "t"] >= 2.5:
        verdict = f"GO (k={k}, target={tg}, {mode})"
md = [__doc__.replace("\n", "  \n"), T.round(3).to_markdown(index=False), f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "burst_scalp_check.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print(T[T.period != "2017→"].round(3).to_string(index=False)); print(verdict)
