"""TRIAD risk-per-trade simulation by account size (research, not advice). Daily R of each brain 2025-01 → 2026-11
(current regime), week-block bootstrap of one-year paths, compounding at a % risk per trade (4:2:1 ratio), then the minimum-lot
check per account. Writes reports/triad_risk_sim.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
from tsr import config  # noqa: E402

RNG = np.random.default_rng(11)
P = config.DATA / "processed"
START, END = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-11-06")


def nyd(ts):
    return pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None).normalize()


# ---------------- daily R per brain (1 R risk per trade, weights included)
v = pd.read_parquet(P / "v12_daily_R.parquet"); v.index = pd.to_datetime(v.index)
LEV = v.v12_R
i5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
TRE = pd.Series(i5.r_tp2.to_numpy(), index=nyd(i5.entry_time)).groupby(level=0).sum()
sw = pd.read_parquet(P / "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
sw = sw[sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC")]
af = pd.read_parquet(P / "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
SWA = pd.concat([pd.Series(sw.r.to_numpy(), index=nyd(sw.entry_time)), pd.Series(af.r.to_numpy(), index=nyd(af.entry_time))]).groupby(level=0).sum()
days = pd.bdate_range(START, END - pd.Timedelta(days=1))
DR = pd.DataFrame({"LEVELS": LEV, "TREND": TRE, "SWARM": SWA}).reindex(days, fill_value=0.0).fillna(0.0)
wk = DR.index - pd.to_timedelta(DR.index.day_of_week, unit="D")
WEEKS = [g.to_numpy() for _, g in DR.groupby(wk)]                       # each: (days_in_week, 3)
RATIO = np.array([1.0, 0.5, 0.25])                                      # LEVELS : TREND : SWARM risk


def simulate(rL, n_paths=5000, n_weeks=52):
    rets, dds, lows = np.empty(n_paths), np.empty(n_paths), np.empty(n_paths)
    for p in range(n_paths):
        pick = RNG.integers(0, len(WEEKS), n_weeks)
        d = np.concatenate([WEEKS[j] for j in pick]) @ (RATIO * rL / 100)   # daily return fraction (simple, compounding below)
        eq = np.cumprod(1 + np.maximum(d, -0.99))
        peak = np.maximum.accumulate(np.r_[1.0, eq])[1:]
        rets[p] = eq[-1] - 1; dds[p] = (eq / peak - 1).min(); lows[p] = eq.min()
    return {"LEVELS risk %": rL, "TREND %": rL / 2, "SWARM %": rL / 4,
            "median 1y return %": 100 * np.median(rets), "bad year (p5) return %": 100 * np.quantile(rets, 0.05),
            "P(losing year) %": 100 * (rets < 0).mean(), "median max DD %": 100 * np.median(dds),
            "bad-case DD (p95) %": 100 * np.quantile(dds, 0.05), "P(DD > 20%) %": 100 * (dds < -0.20).mean(),
            "P(DD > 30%) %": 100 * (dds < -0.30).mean(), "median log growth": float(np.median(np.log1p(rets)))}


GRID = [0.125, 0.25, 0.375, 0.5, 0.75, 1.0, 1.5, 2.0]
S = pd.DataFrame([simulate(r) for r in GRID])
print(S.round(2).to_string(), flush=True)

# profiles: highest median return whose bad-case DD (p95) stays inside the limit
prof = {}
for nm, lim in (("conservative (bad-case DD ≤ 15 %)", -15), ("balanced (bad-case DD ≤ 25 %)", -25), ("aggressive (bad-case DD ≤ 35 %)", -35)):
    ok = S[S["bad-case DD (p95) %"] >= lim]
    prof[nm] = float(ok.sort_values("median 1y return %").iloc[-1]["LEVELS risk %"]) if len(ok) else np.nan
growth = float(S.sort_values("median log growth").iloc[-1]["LEVELS risk %"])

# ---------------- minimum lot per account (0.01 lot = 1 oz = $1 per $1 move)
acc = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
ns = {}
exec(acc, ns)
T = ns["T"]
stop = {"LEVELS": float(T[T.book == "v1.2"].stop.median()), "TREND": float(T[T.book == "INTRA-5"].stop.median()), "SWARM": 15.0}
rows = []
for A in (3_000, 5_000, 10_000, 25_000, 50_000, 100_000):
    # smallest LEVELS-risk % at which every brain's typical stop gives ≥ 0.01 lot (ratio kept 4:2:1)
    need = max(100 * stop["LEVELS"] / A, 2 * 100 * stop["TREND"] / A, 4 * 100 * stop["SWARM"] / A)
    r = {"account $": A, "min LEVELS % for 0.01 lot on all brains": need}
    for nm, rL in prof.items():
        r[nm] = (f"{rL:.3g} % → OK" if rL >= need else f"{rL:.3g} % → below min lot (needs ≥ {need:.2g} %)")
    rows.append(r)
Acc = pd.DataFrame(rows)
md = ["# TRIAD risk per trade by account — simulation (research, not financial advice)\n",
      "Daily R per brain 2025-01 → 2026-11 (TREND = INTRA-5 C+D TP2; SWARM = Phase H $15 proxy 2025 + arm F 2026; LEVELS = v1.2 daily R). "
      "One-year paths = 52 random weeks (week-block bootstrap, 5,000 paths), compounding, ratio LEVELS : TREND : SWARM = 4 : 2 : 1. "
      "DD is on daily closes (intraday equity DD is deeper — 2026 MT5-style A+: −26.8 % vs this method's daily view). The 2025–26 "
      "regime is the best gold has had for these brains: returns here are an upper range, not a forecast. Side cap 30 not modelled.\n",
      "## Risk grid\n", S.round(2).to_markdown(index=False),
      f"\nGrowth-optimal (max median log growth) LEVELS risk: {growth} % — an upper bound, not a target.\n",
      "## Profiles (highest median return whose 1-in-20 bad-year DD stays inside the limit)\n",
      "\n".join(f"- **{k}**: LEVELS {v} % / TREND {v / 2} % / SWARM {v / 4} %" for k, v in prof.items()),
      f"\n## Per account — minimum lot check (typical stops: LEVELS ${stop['LEVELS']:.1f}, TREND ${stop['TREND']:.1f}, SWARM $15)\n",
      Acc.round(3).to_markdown(index=False)]
(config.REPORTS / "triad_risk_sim.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
