"""REVERSE-LOW (user 2026-12-03): take the LOWEST-score candidates in the OPPOSITE direction. Research only.
Every candidate minute has both sides as rows (same entry, real costs), so "reverse a row" = take its paired other-side row.
Bands = decile of the row's score inside the previous 3 months' scores (causal). Rule (before running): REV-D1 or REV-D1..2 passes
only if R/trade > 0, day t >= 2 and >= +0.03R above the month's all-rows mean in EVERY window
(TREND 2017-23 / 2024->end, TP2 R; SWARM 2025 (04-12) / 2026, F15 R). Writes reports/reverse_low_score.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"


def trend():
    R = pd.read_parquet(P / "intra5_rows.parquet", columns=["i", "side", "entry_time"])
    R["p"] = np.load(P / "intra5_scores_regens.npy"); R["r"] = np.load(P / "intra5_dev_tp2_r.npy")
    return R, {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31")}


def swarm():
    U = pd.read_parquet(P / "intra_fx_step3_pool.parquet")
    R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side", "entry_time"])
    R0["r"] = pd.read_parquet(P / "intra_f_stop_labels.parquet", columns=["r_F15"]).r_F15.to_numpy()
    # opposite side R for every row (the pool may hold only one side of a minute: use the label table for the pair)
    R = U.merge(R0, on=["i", "side"], how="left").rename(columns={"score": "p"})
    return R[["i", "side", "entry_time", "p", "r"]], {"2025 (04-12)": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-12-31")}, R0


def deciles(R):
    R = R[np.isfinite(R.p)].copy()
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    months = pd.period_range(R.m.min(), R.m.max(), freq="M"); R["band"] = -1
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.p[R.m.isin(months[k - 3:k])].to_numpy()
        if len(prev) < 100:
            continue
        e = np.quantile(prev, np.linspace(0, 1, 11)); ix = (R.m == M).to_numpy()
        R.loc[ix, "band"] = np.clip(np.searchsorted(e[1:-1], R.p[ix].to_numpy(), side="right"), 0, 9)
    return R[R.band >= 0]


def cell(g, col):
    g = g[np.isfinite(g[col])]
    d = g.groupby("d")[col].sum()
    return {"rows": len(g), "R/trade": g[col].mean(), "excess": (g[col] - g.mmean).mean(),
            "day t": d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 2 else np.nan}


out, verdict = [__doc__.replace("\n", "  \n"), ""], []
for name in ("TREND", "SWARM"):
    if name == "TREND":
        R, WIN = trend(); pairs = R[["i", "side", "r"]]
    else:
        R, WIN, pairs = swarm()
    opp = pairs.assign(side=-pairs.side).rename(columns={"r": "r_rev"})[["i", "side", "r_rev"]].drop_duplicates(["i", "side"])
    R = deciles(R).merge(opp, on=["i", "side"], how="left")
    allrows = pairs.merge(R[["i", "m"]].drop_duplicates("i"), on="i")
    R["mmean"] = R.m.map(allrows.groupby("m").r.mean())
    rows = []
    for w, (a, b) in WIN.items():
        g = R[(R.d >= pd.Timestamp(a).date()) & (R.d <= pd.Timestamp(b).date())]
        for lab, msk in (("D1", g.band == 0), ("D1-D2", g.band <= 1), ("D1-D3", g.band <= 2), ("D10 (check)", g.band == 9)):
            x = g[msk]
            rows.append({"window": w, "band": lab, "own side R": x.r.mean(), **{f"REVERSED {k}": v for k, v in cell(x, "r_rev").items()}})
    T = pd.DataFrame(rows)
    for lab in ("D1", "D1-D2"):
        s = T[T.band == lab]
        ok = ((s["REVERSED R/trade"] > 0) & (s["REVERSED day t"] >= 2) & (s["REVERSED excess"] >= 0.03)).all()
        verdict.append(f"- {name} reversed {lab}: {'PASS' if ok else 'FAIL'}")
    out += [f"## {name}", "", T.round(3).to_markdown(index=False), ""]
    print(name); print(T.round(3).to_string(index=False))
out += ["## Verdict", "", *verdict, ""]
(config.ROOT / "reports" / "reverse_low_score.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(verdict))
