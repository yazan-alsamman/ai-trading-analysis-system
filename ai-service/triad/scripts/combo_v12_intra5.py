"""v1.2 (walk-forward 2019-25 + 2026 lockbox trades) + INTRA-5 C+D TP2 (data/processed/intra5_daily_R.parquet) as one daily book.
Weights are per-trade risk in v1.2 R units: v1.2 1R (0.25% of equity) + INTRA-5 at w (0.125% = 0.5)."""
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
vday = V.groupby(V.entry_time.dt.tz_convert("America/New_York").dt.date).pnl.sum()
I = pd.read_parquet(config.DATA / "processed" / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
end = min(vday.index.max(), I.index.max())
rows = []
for per, lo in (("2019-23", "2019-01-01"), ("2024-26", "2024-01-01"), ("2025-26", "2025-01-01")):
    hi = "2023-12-31" if per == "2019-23" else str(end)
    days = I.index[(I.index >= pd.Timestamp(lo).date()) & (I.index <= pd.Timestamp(hi).date())]
    v = vday.reindex(days, fill_value=0.0); i = I.reindex(days, fill_value=0.0)
    for wv, wi, lab in ((1, 0, "v1.2 alone (0.25%)"), (0, 0.5, "INTRA-5 TP2 alone (0.125%)"), (1, 0.5, "COMBINED v1.2 0.25% + INTRA-5 0.125%")):
        s = wv * v + wi * i; eq = s.cumsum(); dd = (eq - eq.cummax()).min()
        rows.append({"period": per, "book": lab, "total R(v1.2 units)": s.sum(), "approx % (x0.25)": 0.25 * s.sum(),
                     "maxDD R": dd, "approx DD %": 0.25 * dd, "ret/DD": s.sum() / abs(dd), "Sharpe(d)": s.mean() / s.std() * np.sqrt(252),
                     "corr v12-intra5": np.corrcoef(v, i)[0, 1]})
T = pd.DataFrame(rows)
(config.REPORTS / "combo_v12_intra5.md").write_text(__doc__ + "\n\n" + T.round(3).to_markdown(index=False), encoding="utf-8")
pd.set_option("display.width", 250); print(T.round(3).to_string(index=False)); print("data end", end)
