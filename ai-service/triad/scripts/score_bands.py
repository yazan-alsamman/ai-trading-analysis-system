"""SCORE-BANDS (user idea 2026-12-03: rejected candidates with scores near zero, positive or negative, may be profitable).
Research only; live stack untouched. Stored walk-forward OOS scores, every candidate row (both sides).

Band = decile of the row's score inside the PREVIOUS 3 months' score distribution (causal, same data the threshold uses).
Rule written before running: a band is a new candidate only if, in EVERY window, its R/trade > 0 with day-clustered t >= 2
AND it beats the same month's all-rows mean (random pick placebo) by >= +0.03R. Windows: TREND 2017-23 and 2024->end (TP2 R);
SWARM 2025 (04-12) and 2026 (F15 R). The "near zero" band = deciles whose score range contains 0 (reported separately).
Writes reports/score_bands.md.
"""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"


def load_trend():
    R = pd.read_parquet(P / "intra5_rows.parquet", columns=["entry_time"])
    R["p"] = np.load(P / "intra5_scores_regens.npy"); R["r"] = np.load(P / "intra5_dev_tp2_r.npy")
    return R, {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31")}


def load_swarm():
    U = pd.read_parquet(P / "intra_fx_step3_pool.parquet")
    R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side", "entry_time"])
    R0["r"] = pd.read_parquet(P / "intra_f_stop_labels.parquet", columns=["r_F15"]).r_F15.to_numpy()
    R = U.merge(R0, on=["i", "side"], how="left").rename(columns={"score": "p"})[["entry_time", "p", "r"]]
    return R, {"2025 (04-12)": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-12-31")}


def bands(R):
    R = R[np.isfinite(R.p) & np.isfinite(R.r)].copy()
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    months = pd.period_range(R.m.min(), R.m.max(), freq="M")
    R["band"] = -1; R["lo"] = np.nan; R["hi"] = np.nan
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.p[R.m.isin(months[k - 3:k])].to_numpy()
        if len(prev) < 100:
            continue
        edges = np.quantile(prev, np.linspace(0, 1, 11)); idx = (R.m == M).to_numpy()
        b = np.clip(np.searchsorted(edges[1:-1], R.p[idx].to_numpy(), side="right"), 0, 9)
        R.loc[idx, "band"] = b
        R.loc[idx, "lo"] = edges[b]; R.loc[idx, "hi"] = edges[b + 1]
    R = R[R.band >= 0]
    R["near0"] = (R.lo <= 0) & (R.hi >= 0)
    R["excess"] = R.r - R.groupby("m").r.transform("mean")
    return R


def cell(g):
    d = g.groupby("d").r.sum(); e = g.groupby("d").excess.sum()
    return {"rows": len(g), "R/trade": g.r.mean(), "excess vs month": g.excess.mean(),
            "day t": d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 2 else np.nan,
            "excess day t": e.mean() / e.std() * np.sqrt(len(e)) if len(e) > 2 else np.nan,
            "score range": f"{g.p.min():+.2f}..{g.p.max():+.2f}"}


out = [__doc__.replace("\n", "  \n"), ""]
verdict = []
for name, loader in (("TREND", load_trend), ("SWARM", load_swarm)):
    R, WIN = loader(); R = bands(R)
    rows = []
    for w, (a, b) in WIN.items():
        g = R[(R.d >= pd.Timestamp(a).date()) & (R.d <= pd.Timestamp(b).date())]
        for bd in range(10):
            rows.append({"window": w, "band": f"D{bd + 1}", **cell(g[g.band == bd])})
        rows.append({"window": w, "band": "NEAR-0", **cell(g[g.near0])})
        rows.append({"window": w, "band": "ALL rows", **cell(g)})
    T = pd.DataFrame(rows)
    for bd in [f"D{k}" for k in range(1, 11)] + ["NEAR-0"]:
        s = T[T.band == bd]
        ok = ((s["R/trade"] > 0) & (s["day t"] >= 2) & (s["excess vs month"] >= 0.03)).all()
        if ok:
            verdict.append(f"- {name} {bd}: PASS")
    near = T[T.band == "NEAR-0"]
    verdict.append(f"- {name} NEAR-0: " + " / ".join(f"{r.window} {r['R/trade']:+.3f} (t {r['day t']:.1f}, excess {r['excess vs month']:+.3f})"
                                                  for _, r in near.iterrows()))
    out += [f"## {name}", "", T.round(3).to_markdown(index=False), ""]
    print(name); print(T.round(3).to_string(index=False))
out += ["## Verdict (bands that pass every window; NEAR-0 line is info)", "", *verdict, ""]
(config.ROOT / "reports" / "score_bands.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(verdict))
