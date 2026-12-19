"""Monthly re-tuning of BOTX on the trailing 6 months (user 2026-11-27: strategies are re-checked and adapted to the current
regime). The adaptation PROCEDURE is fixed here and tested walk-forward on 2016 -> 2026-11. Fixed before running.

GRID (18): target {0.4, 0.6, 1.0} x stop, E2 lot {1, 2}, 60-min move threshold {0.2, 0.3, 0.5} x H1 ATR. Each config runs as a
one-setup-at-a-time book (STANDARD costs, as bot_mgmt.py).
POLICIES, each month M:
  FIXED            target 1.0, E2 x2, threshold 0.3 (today's BOTX), always on.
  FIXED+SWITCH     the same, only if its last 3 months' avg R > 0 (today's live switch).
  ADAPTIVE         the config with the best avg R per setup over the previous 6 months (>= 4 setups/day), always on.
  ADAPTIVE+SWITCH  the same, but only if that best config's 6-month avg R > 0 (otherwise flat).
GATE: ADAPTIVE+SWITCH total R over 2016-07 -> 2026-11 > FIXED+SWITCH, t >= 2, max DD not deeper, and 2024-26 R not lower.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from bot_sim import cands_thr  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402

STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
idx = bars.index
lv = build_levels(bars, 25.0)
A = htf_atr(bars, "1h", 24).to_numpy()
mins = lv["mins"].to_numpy()
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy())), side="left") - 1).astype(np.int64)
ok = (mins >= 30) & (mins < 22 * 60 - 10) & (idx <= pd.Timestamp("2026-11-26 08:00", tz="UTC"))
arr = (bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy(), STD.effective_spread(bars["spread"]))
MON = {}
for tpm in (0.4, 0.6, 1.0):
    for e2m in (1.0, 2.0):
        for thr in (0.2, 0.3, 0.5):
            C = pd.DataFrame(cands_thr(*arr, A, end_i, ok, STD.slip_market, tpm, e2m, thr), columns=["i", "R", "j"])
            take, busy = [], -1
            for r in C.itertuples():
                if r.i > busy:
                    take.append(r.Index)
                    busy = r.j
            Bk = C.loc[take]
            m = idx[Bk.i.to_numpy()].tz_convert(None).to_period("M")
            MON[(tpm, e2m, thr)] = pd.DataFrame({"m": m, "R": Bk.R.to_numpy()}).groupby("m").R.agg(["size", "sum"])
            print((tpm, e2m, thr), len(Bk), round(Bk.R.mean(), 4), flush=True)
allm = pd.period_range("2016-01", "2026-11", freq="M")
N = pd.DataFrame({k: v["size"].reindex(allm, fill_value=0) for k, v in MON.items()})
S = pd.DataFrame({k: v["sum"].reindex(allm, fill_value=0) for k, v in MON.items()})
tdays = pd.Series(pd.bdate_range("2016-01-01", "2026-11-30")).dt.to_period("M").value_counts().reindex(allm)
FIX = (1.0, 2.0, 0.3)
picks = []
pol = {"FIXED": [], "FIXED+SWITCH": [], "ADAPTIVE": [], "ADAPTIVE+SWITCH": []}
for k_, M in enumerate(allm):
    if k_ < 6:
        continue
    n6, s6 = N.iloc[k_ - 6:k_].sum(), S.iloc[k_ - 6:k_].sum()
    perday = n6 / tdays.iloc[k_ - 6:k_].sum()
    avg6 = (s6 / n6.replace(0, np.nan)).where(perday >= 4)
    best = avg6.idxmax() if avg6.notna().any() else FIX
    f3 = S[FIX].iloc[k_ - 3:k_].sum() / max(N[FIX].iloc[k_ - 3:k_].sum(), 1)
    pol["FIXED"].append((M, N[FIX].iloc[k_], S[FIX].iloc[k_]))
    pol["FIXED+SWITCH"].append((M, N[FIX].iloc[k_] if f3 > 0 else 0, S[FIX].iloc[k_] if f3 > 0 else 0.0))
    pol["ADAPTIVE"].append((M, N[best].iloc[k_], S[best].iloc[k_]))
    on = bool(avg6.get(best, -1) > 0)
    pol["ADAPTIVE+SWITCH"].append((M, N[best].iloc[k_] if on else 0, S[best].iloc[k_] if on else 0.0))
    picks.append({"month": str(M), "best (target, E2, thr)": str(best), "its 6-m avg R": avg6.get(best, np.nan), "ON": on})
out, yr = [], {}
for name, L in pol.items():
    P = pd.DataFrame(L, columns=["m", "n", "sum"])
    eq = P["sum"].cumsum().to_numpy()
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    on_ = P[P.n > 0]
    t = on_["sum"].mean() / (on_["sum"].std() / np.sqrt(len(on_))) if len(on_) > 2 else np.nan
    out.append({"policy": name, "months traded": int((P.n > 0).sum()), "setups": int(P.n.sum()), "total R": P["sum"].sum(),
                "avg R/setup": P["sum"].sum() / max(P.n.sum(), 1), "t (monthly)": t, "max DD (R)": dd,
                "R 2024-26": P[P.m.astype(str) >= "2024-01"]["sum"].sum()})
    yr[name] = P.groupby(P.m.dt.year)["sum"].sum()
T = pd.DataFrame(out)
Y = pd.DataFrame(yr)
fs, ad = T.set_index("policy").loc["FIXED+SWITCH"], T.set_index("policy").loc["ADAPTIVE+SWITCH"]
okg = (ad["total R"] > fs["total R"] and ad["t (monthly)"] >= 2 and ad["max DD (R)"] >= fs["max DD (R)"]
       and ad["R 2024-26"] >= fs["R 2024-26"])
PK = pd.DataFrame(picks)
md = [__doc__.replace("\n", "  \n"), "## Policies 2016-07 -> 2026-11\n", T.round(3).to_markdown(index=False), "\n## R by year\n",
      Y.round(1).to_markdown(), f"\n**Verdict ADAPTIVE+SWITCH vs FIXED+SWITCH: {'PASS' if okg else 'FAIL'}**",
      "\n## Monthly picks (last 18 months)\n", PK.tail(18).round(3).to_markdown(index=False),
      "\n## How often each config was picked\n", PK["best (target, E2, thr)"].value_counts().to_frame("months").to_markdown()]
(config.REPORTS / "botx_adaptive.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:6]))
