"""The chosen management (target 1 × stop, E2 limit 15% deeper with 2× lot, no BE) on 2016 → 2026-11, always-on and with the
3-month ON/OFF switch. Information for the user (the variant was chosen on 2024-01→2025-06)."""
import io, sys
from contextlib import redirect_stdout
import numpy as np, pandas as pd
sys.path.insert(0, "scripts")
from bot_sim import cands
from tsr import config
from tsr.costs import CostModel
from tsr.data import load_bars
from tsr.levels import build_levels, day_end_utc, htf_atr
STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet"); b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index(); bars = bars[~bars.index.duplicated()]
idx = bars.index; lv = build_levels(bars, 25.0); A = htf_atr(bars, "1h", 24).to_numpy(); mins = lv["mins"].to_numpy()
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
ok = (mins >= 30) & (mins < 22 * 60 - 10) & (idx <= pd.Timestamp("2026-11-26 08:00", tz="UTC"))
C = pd.DataFrame(cands(bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(),
                       STD.effective_spread(bars["spread"]), A, end_i, ok, STD.slip_market, 1.0, 2.0, False), columns=["i", "R", "j"])
take, busy = [], -1
for r in C.itertuples():
    if r.i > busy:
        take.append(r.Index); busy = r.j
H = C.loc[take].copy(); H["ts"] = idx[H.i.to_numpy()]; H["month"] = H.ts.dt.tz_convert(None).dt.to_period("M")
M = H.groupby("month").R.agg(["size", "sum"]); M = M.reindex(pd.period_range(M.index.min(), M.index.max(), freq="M"), fill_value=0)
on = (M["sum"].rolling(3).sum().shift(1) / M["size"].rolling(3).sum().shift(1)) > 0
H["on"] = H.month.map(on).fillna(False)
Y = H.groupby(H.ts.dt.year).agg(setups=("R", "size"), avg_R=("R", "mean"), total_R=("R", "sum"),
                                 switched_R=("R", lambda x: x[H.loc[x.index, "on"]].sum()))
(config.DATA / "live").mkdir(exist_ok=True)
H.to_parquet(config.DATA / "raw" / "bots" / "botx_history.parquet")
pd.DataFrame({"month": M.index.astype(str), "n": M["size"].to_numpy(), "sum_R": M["sum"].to_numpy()}).to_csv(config.DATA / "live" / "botx_seed_monthly.csv", index=False)
sw = H[H.on]; eq = np.cumsum(sw.R.to_numpy())
md = ["## History of the chosen management (target 1R, E2 ×2)\n", Y.round(3).to_markdown(),
      f"\nAlways on {H.R.mean():+.3f}R total {H.R.sum():+.0f}R | switch: on {int(on.sum())}/{len(on)} months, {len(sw)} setups, {sw.R.mean():+.3f}R "
      f"(t {sw.R.mean() / (sw.R.std() / np.sqrt(len(sw))):.2f}), total {sw.R.sum():+.0f}R, max DD {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():.0f}R"]
with open(config.REPORTS / "bot_mgmt.md", "a", encoding="utf-8") as f:
    f.write("\n\n" + "\n".join(md))
print("\n".join(md))
