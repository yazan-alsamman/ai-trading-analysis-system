"""Correlation of BOTX (rebuilt bot, research history) with v1.2 (walk-forward 2019–2025 + 2026 lockbox trades)."""
import numpy as np, pandas as pd
from tsr import calendar as cal_mod, config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.pipeline import apply_v12, build_trades, walk_forward
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
p, _ = walk_forward(t, X)
d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
d = d[d.entry_time < "2026-01-01"][["entry_time", "pnl"]]
lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_time", "pnl"]]
V = pd.concat([d, lb]); V["entry_time"] = pd.to_datetime(V.entry_time, utc=True)
H = pd.read_parquet(config.DATA / "raw" / "bots" / "botx_history.parquet")
dayf = lambda ts: ts.dt.tz_convert("America/New_York").dt.date  # noqa: E731
vd = V.groupby(dayf(V.entry_time)).pnl.sum(); bd = H.groupby(dayf(H.ts)).R.sum()
mf = lambda ts: ts.dt.tz_convert(None).dt.to_period("M")  # noqa: E731
vm = V.groupby(mf(V.entry_time)).pnl.sum(); bm = H.groupby(mf(H.ts)).R.sum()
rows = []
for a, b in ((2019, 2026), (2024, 2026), (2026, 2026)):
    D = pd.concat([vd.rename("v"), bd.rename("b")], axis=1).fillna(0)
    D = D[[a <= x.year <= b for x in D.index]]
    M = pd.concat([vm.rename("v"), bm.rename("b")], axis=1).fillna(0)
    M = M[[a <= x.year <= b for x in M.index]]
    lose = M.v < 0
    rows.append({"years": f"{a}–{b}", "daily corr": D.corr().iloc[0, 1], "monthly corr": M.corr().iloc[0, 1],
                 "v1.2 losing months": int(lose.sum()), "BOTX R in those months": M.b[lose].sum(),
                 "BOTX positive in those months": f"{(M.b[lose] > 0).mean():.0%}" if lose.any() else "-"})
T = pd.DataFrame(rows)
print(T.round(3).to_string(index=False))
with open(config.REPORTS / "bot_mgmt.md", "a", encoding="utf-8") as f:
    f.write("\n\n## Correlation with v1.2 (BOTX always-on research history)\n\n" + T.round(3).to_markdown(index=False))
