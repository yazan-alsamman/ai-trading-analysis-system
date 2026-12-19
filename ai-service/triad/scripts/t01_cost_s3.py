"""T01-AUDIT follow-up: confirmed FxPro commission #US30 = $1.5 per lot per deal (user screenshot 2026-12-02, contract 1).
S3 = $1.5 per contract per side on every index (others ASSUMED equal until confirmed), price converted to USD with our FX M1.
Writes an appendix to research_v3/tracks/dirml_evolution/T01_AUDIT_results.md."""
import numpy as np, pandas as pd
from tsr import config
from tsr.data import load_bars
LAB = "C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/"
IDX = ["US30", "US500", "NAS100", "GER40", "UK100", "JP225"]
FXMAP = {"GER40": ("EURUSD", "mul"), "UK100": ("GBPUSD", "mul"), "JP225": ("USDJPY", "div")}
h = pd.read_parquet(LAB + "dirml_preds_lvl1_bag5.parquet", columns=["market", "t0", "V", "pred", "y2", "cost_r"])
f = pd.read_parquet(LAB + "dirml_final_2026_preds.parquet", columns=["market", "t0", "V", "pred_f1", "y2", "cost_r"]).rename(columns={"pred_f1": "pred"})
S = pd.concat([h, f], ignore_index=True)
S = S[np.isfinite(S.pred) & np.isfinite(S.y2) & np.isfinite(S.cost_r) & (S.V > 0)]
S = S[S.pred.abs() > 3 * S.cost_r].copy()
S["t"] = pd.to_datetime(S.t0, utc=True); S["year"] = S.t.dt.year; S["side"] = np.sign(S.pred)
S = S[(S.year >= 2019) & (S.t < pd.Timestamp("2026-11-06", tz="UTC"))].reset_index(drop=True)
S["px"] = np.nan; S["usd"] = 1.0
for mk in IDX:
    b = pd.read_parquet(LAB + f"dirml_dev_5m_{mk}_rawclock.parquet", columns=["ts_utc", "open"])
    ts = pd.to_datetime(b.ts_utc, utc=True).astype("int64").to_numpy(); m = (S.market == mk).to_numpy()
    j = np.clip(np.searchsorted(ts, S.loc[m, "t0"].to_numpy(), side="right") - 1, 0, len(ts) - 1); S.loc[m, "px"] = b.open.to_numpy(float)[j]
    if mk in FXMAP:
        sym, how = FXMAP[mk]; fx = load_bars(sym, allow_lockbox=True).close
        k = np.clip(fx.index.as_unit("ns").asi8.searchsorted(S.loc[m, "t0"].to_numpy(), side="right") - 1, 0, len(fx) - 1)
        v = fx.to_numpy()[k]; S.loc[m, "usd"] = v if how == "mul" else 1 / v
isidx = S.market.isin(IDX).to_numpy()
S["add_S3"] = np.where(isidx, 2 * 1.5 / (S.px * S.usd) * 1e4 / S.V, 0.0)
S["R"] = (S.side * S.y2 - S.cost_r - S.add_S3) / 6.0
rng = np.random.default_rng(20261202)
L = ["\n## Follow-up — S3 = confirmed $1.5 per lot per deal (#US30; other indices ASSUMED equal), FX-converted\n",
     "Median added cost per trade (R): " + ", ".join(f"{mk} {S.loc[S.market == mk, 'add_S3'].median() / 6:.3f}" for mk in IDX) + "\n",
     "| subset | 2019–21 | 2022–23 | 2024–25 | 2026 (known) | total 2019–25 | random-side q95 | gate |", "|---|---|---|---|---|---|---|---|"]
for sub, mks in {"ALL": None, "GOLD": ["XAUUSD"], "US-IDX": ["US30", "US500", "NAS100"], "NONUS-IDX": ["GER40", "UK100", "JP225"],
                 "US30 only (fully confirmed)": ["US30"]}.items():
    g = S if mks is None else S[S.market.isin(mks)]
    per = [g[(g.year >= a) & (g.year <= b)].R.mean() for a, b in ((2019, 2021), (2022, 2023), (2024, 2025), (2026, 2026))]
    dev = g[g.year <= 2025]
    q = np.quantile([float((rng.choice([-1, 1], len(dev)) * dev.y2.values / 6 - (dev.cost_r + dev.add_S3).values / 6).sum()) for _ in range(200)], 0.95)
    ok = all(x > 0 for x in per[:3]) and dev.R.sum() > q
    L.append(f"| {sub} | " + " | ".join(f"{x:+.3f}" for x in per) + f" | {dev.R.sum():+.1f} | {q:+.1f} | {'PASS' if ok else 'FAIL'} |")
by = S.groupby("market").agg(n=("R", "size"), R=("R", "mean"), total=("R", "sum"))
L += ["", "By market (S3, 2019 → 2026-11-05):", "", by.to_markdown(floatfmt=".3f"),
      "", "Delay and TRIAD-correlation conditions are unchanged from the main run (5-min keeps 59–70%; corr ≈ −0.02)."]
open(config.ROOT / "research_v3/tracks/dirml_evolution/T01_AUDIT_results.md", "a", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
