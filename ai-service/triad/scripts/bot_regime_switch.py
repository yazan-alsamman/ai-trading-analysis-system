"""ON/OFF switch for the bot replica by its own recent results (user 2026-11-27). Fixed BEFORE running.

Replica = bot_replica.py rule, no filter, no time stop, STANDARD costs, one setup at a time, run on 2016-01 → 2026-11-26
(dev file + 2026 lockbox + the user's MT5 pull for Nov 2026). The replica is always tracked on paper; real trading in month M
happens only if the replica's average R per setup over the previous L months was > 0.
MAIN: L = 3 months. Also shown: L = 1 and 6, and always-on.
GATE (MAIN, whole period): total R of the traded months > 0 with t ≥ 2 (per setup), better than always-on, and the max drawdown
(in R) smaller than always-on's.
"""
import io
import sys
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
with redirect_stdout(io.StringIO()):
    import bot_replica as BR
from tsr import config
from tsr.data import load_bars

b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
df = BR.book(bars, BR.STD, 0)
df = df[df.ts <= "2026-11-26 08:00"]
df["month"] = df.ts.dt.tz_convert(None).dt.to_period("M")
M = df.groupby("month").R.agg(["size", "mean", "sum"])
M = M.reindex(pd.period_range(M.index.min(), M.index.max(), freq="M"), fill_value=0)


def switched(L):
    trail = M["sum"].rolling(L).sum().shift(1) / M["size"].rolling(L).sum().shift(1)
    on = (trail > 0).reindex(M.index).fillna(False)
    return on


def stats(on, name):
    t = df[df.month.isin(on[on].index)]
    r = t.R.to_numpy()
    eq = np.cumsum(r)
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(r) else 0
    yr = t.groupby(t.ts.dt.year).R.agg(["size", "sum"])
    return {"rule": name, "months on": f"{int(on.sum())}/{len(on)}", "setups": len(r), "total R": r.sum(),
            "avg R": r.mean() if len(r) else np.nan, "t": r.mean() / (r.std() / np.sqrt(len(r))) if len(r) > 2 else np.nan,
            "max DD (R)": dd}, yr["sum"].rename(name)


rows, yrs = [], []
for L, name in ((None, "always on"), (3, "MAIN: last 3 months > 0"), (1, "last month > 0"), (6, "last 6 months > 0")):
    on = pd.Series(True, index=M.index) if L is None else switched(L)
    st, y = stats(on, name)
    rows.append(st); yrs.append(y)
R = pd.DataFrame(rows)
Y = pd.concat(yrs, axis=1).fillna(0)
a, m = R.iloc[0], R.iloc[1]
ok = m["total R"] > 0 and m.t >= 2 and m["total R"] > a["total R"] and m["max DD (R)"] > a["max DD (R)"]
md = [__doc__.replace("\n", "  \n"), "## Whole period\n", R.round(3).to_markdown(index=False), "\n## Total R by year\n", Y.round(1).to_markdown(),
      "\n## Months (replica on paper: setups, avg R)\n", M.assign(on_MAIN=switched(3)).round(3).to_markdown(),
      f"\n**MAIN verdict: {'PASS' if ok else 'FAIL'}**"]
(config.REPORTS / "bot_regime_switch.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:5]) + "\n" + md[-1])
