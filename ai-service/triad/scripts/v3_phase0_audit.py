"""TRIAD v3 Phase 0 — opportunity audit (F0-01, F0-02, F0-03, descriptive). Writes
research_v3/reports/final/TRIAD_V3_OPPORTUNITY_AUDIT_numbers.md and research_v3/portfolio/attribution/*.parquet.
Policy: research_v3/TRIAD_V3_VALIDATION_POLICY.md. Decides nothing."""
import hashlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.levels import build_levels  # noqa: E402

P = config.DATA / "processed"; OUT = config.ROOT / "research_v3"
LAB = "C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/"
W = {"LEVELS": 1.0, "TREND": 0.5, "SWARM": 0.25}               # v1.2-R units (4:2:1)
END = pd.Timestamp("2026-11-05").date()
RNG = np.random.default_rng(20261202)
L = []


def md(df, f=".3f"):
    return df.to_markdown(floatfmt=f)


def stats(d):
    d = d.astype(float); eq = d.cumsum(); dd = (eq - eq.cummax()).min()
    pos = d[d > 0].sort_values(ascending=False)
    n50 = int(np.searchsorted(pos.cumsum().to_numpy(), 0.5 * d.sum()) + 1) if d.sum() > 0 else np.nan
    q = d.quantile(0.05)
    return dict(days=len(d), total=d.sum(), mean=d.mean(), sharpe=d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan,
                maxDD=dd, ret_dd=d.sum() / -dd if dd < 0 else np.nan, worst_day=d.min(), ES5=d[d <= q].mean(),
                pos_days=(d > 0).mean(), median=d.median(), top5_share=d.nlargest(5).sum() / d.sum(),
                top20_share=d.nlargest(20).sum() / d.sum(), days_to_50pct=n50)


def main():
    D = load(); bars = D["bars"]; idx = D["idx"]
    lv = build_levels(bars, 25.0); a = context_arrays(bars, lv)
    spr = COST.effective_spread(bars["spread"]); o = D["o"]
    day = pd.to_datetime(D["day"]).date if not isinstance(D["day"][0], type(END)) else D["day"]
    day = pd.Series(pd.to_datetime(D["day"])).dt.date.to_numpy()

    # ---------------- trades of the three brains
    tr = []
    for brain, f in (("LEVELS", "levels_A15N"), ("TREND", "trend_A10R2"), ("SWARM", "swarm_F15N")):
        t = pd.read_parquet(P / f"sltp_trail_{f}_trades.parquet")
        t["brain"] = brain; t["u"] = t.r * t.w * W[brain]
        tr.append(t[["brain", "side", "entry_idx", "exit_idx", "force_i", "entry_px", "risk", "r", "w", "u", "reason"]])
    T = pd.concat(tr, ignore_index=True)
    T["day"] = day[T.entry_idx.to_numpy()]
    T = T[(T.day >= pd.Timestamp("2019-01-01").date()) & (T.day <= END)].reset_index(drop=True)
    # cost in R and price at the forced exit (did the day prove the side right?)
    ei, xi, fi = T.entry_idx.to_numpy(), T.exit_idx.to_numpy(), np.minimum(T.force_i.to_numpy(), len(o) - 1)
    slip_x = np.where(T.reason == "sl", COST.slip_stop, COST.slip_market)
    T["cost_r"] = (spr[ei] + COST.slip_market + slip_x + 2 * COST.commission_per_unit_side) / T.risk
    T["gross_r"] = T.r + T.cost_r
    T["day_end_r"] = T.side * (o[fi] - (T.entry_px - np.where(T.side > 0, spr[ei] + COST.slip_market, -COST.slip_market))) / T.risk

    # ---------------- gold per trading day
    G = pd.DataFrame({"day": day, "o": bars.open.to_numpy(), "h": bars.high.to_numpy(), "l": bars.low.to_numpy(),
                      "c": bars.close.to_numpy(), "atr_d1": a["atr_d1"], "spread": bars.spread.to_numpy()})
    G = G.groupby("day").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), atr_d1=("atr_d1", "first"))
    G["range_rel"] = (G.h - G.l) / G.atr_d1; G["move_rel"] = (G.c - G.o) / G.atr_d1
    G["trendness"] = (G.c - G.o).abs() / (G.h - G.l)
    cal = cal_mod.load_all(); ev = cal[(cal.currency == "USD") & (cal.importance >= 3)]
    evd = pd.to_datetime(ev.ts, utc=True)
    evday = pd.Series(day[np.clip(idx.searchsorted(evd), 0, len(idx) - 1)]).unique()
    G["news"] = G.index.isin(evday)
    G = G[(G.index >= pd.Timestamp("2019-01-01").date()) & (G.index <= END)]
    G["vol_q"] = pd.qcut(G.range_rel.rank(method="first"), 5, labels=["Q1 quiet", "Q2", "Q3", "Q4", "Q5 wild"])

    days = G.index
    B = T.pivot_table(index="day", columns="brain", values="u", aggfunc="sum").reindex(days).fillna(0.0)
    for b in W:
        if b not in B:
            B[b] = 0.0
    B["TRIAD2"] = B.LEVELS + B.TREND; B["TRIAD"] = B.LEVELS + B.TREND + B.SWARM
    B["traded"] = T.groupby("day").size().reindex(days).fillna(0) > 0
    sw_start = pd.Timestamp("2025-04-01").date()

    # ================= F0-01 baseline
    L.append("# TRIAD v3 Phase 0 — audit numbers (generated)\n")
    L.append(f"Script sha256 {hashlib.sha256(open(__file__, 'rb').read()).hexdigest()[:16]}. Trading days 18:00→17:00 NY. "
             "R in v1.2 units (LEVELS×w + TREND×0.5 + SWARM×0.25). LEVELS/TREND from 2019, SWARM from 2025-04. Window ends 2026-11-05.\n")
    y26 = B[(B.index >= pd.Timestamp("2026-01-01").date()) & B.traded]
    t26 = y26.TRIAD.sort_values(ascending=False)
    L.append("## F0-01 Baseline reproduction (2026-01-01 → 2026-11-05, traded days)\n")
    L.append(f"Days {len(t26)}; total {t26.sum():+.1f}R; best 20 days {t26.head(20).sum():+.1f}R; other days {t26.iloc[20:].sum():+.1f}R; "
             f"positive days {(t26 > 0).mean():.0%}; median day {t26.median():+.2f}R. "
             "Expert-file baseline (TRIAD-A+ book): 210 days, +338.8R, best 20 +369.8R, other 190 −31R, 45% positive, median −0.26R.\n")
    rows = {}
    for lab, lo, hi, col in (("TRIAD-2 2019–21", "2019-01-01", "2021-12-31", "TRIAD2"), ("TRIAD-2 2022–23", "2022-01-01", "2023-12-31", "TRIAD2"),
                             ("TRIAD-2 2024–25", "2024-01-01", "2025-12-31", "TRIAD2"), ("TRIAD-2 2026", "2026-01-01", "2026-12-31", "TRIAD2"),
                             ("TRIAD-3 2025-04→", "2025-04-01", "2026-12-31", "TRIAD")):
        s = B[(B.index >= pd.Timestamp(lo).date()) & (B.index <= pd.Timestamp(hi).date())][col]
        rows[lab] = stats(s)
    L.append("### Daily statistics by period (all trading days, no-trade days = 0)\n")
    L.append(md(pd.DataFrame(rows).T) + "\n")

    # ================= F0-02 attribution
    L.append("## F0-02 P&L attribution\n")
    X = B[(B.index >= sw_start) & B.traded].copy()                   # TRIAD-3 window, traded days
    q90, q10 = X.TRIAD.quantile(0.9), X.TRIAD.quantile(0.1)
    X["bucket"] = np.select([X.TRIAD >= q90, X.TRIAD > 0.5, X.TRIAD.abs() <= 0.5, X.TRIAD > q10],
                            ["1 top 10%", "2 other profitable", "3 flat (|R|≤0.5)", "4 moderate losing"], "5 worst 10%")
    X = X.join(G)
    agg = X.groupby("bucket").agg(days=("TRIAD", "size"), TRIAD=("TRIAD", "sum"), LEVELS=("LEVELS", "sum"), TREND=("TREND", "sum"),
                                  SWARM=("SWARM", "sum"), range_rel=("range_rel", "median"), trendness=("trendness", "median"),
                                  news_share=("news", "mean"))
    L.append("### TRIAD-3 day buckets (2025-04 → 2026-11-05, traded days)\n")
    L.append(md(agg) + "\n")
    nt = B[(B.index >= sw_start) & ~B.traded]
    L.append(f"No-trade days in the same window: {len(nt)}.\n")

    L.append("### Q1/Q2 — where TRIAD-3 loses: by gold day volatility (range ÷ D1 ATR quintile over 2019–26) and day shape\n")
    X["shape"] = pd.cut(X.trendness, [0, 0.33, 0.66, 1.01], labels=["chop (close mid-range)", "mixed", "trend (close at extreme)"])
    g1 = X.groupby("vol_q", observed=True).agg(days=("TRIAD", "size"), total=("TRIAD", "sum"), mean=("TRIAD", "mean"),
                                               losing_days=("TRIAD", lambda s: (s < 0).sum()), loss_sum=("TRIAD", lambda s: s[s < 0].sum()))
    g2 = X.groupby("shape", observed=True).agg(days=("TRIAD", "size"), total=("TRIAD", "sum"), mean=("TRIAD", "mean"),
                                               losing_days=("TRIAD", lambda s: (s < 0).sum()), loss_sum=("TRIAD", lambda s: s[s < 0].sum()))
    g3 = X.groupby("news").agg(days=("TRIAD", "size"), total=("TRIAD", "sum"), mean=("TRIAD", "mean"))
    L.append(md(g1) + "\n\n" + md(g2) + "\n\nUSD high-impact news day:\n\n" + md(g3) + "\n")

    L.append("### Q3 — why losing trades lose (TRIAD-3 window; R weighted in v1.2 units)\n")
    Tl = T[(T.day >= sw_start) & (T.r < 0)].copy()
    wgt = Tl.w * Tl.brain.map(W)
    Tl["why"] = np.select([Tl.gross_r >= 0, (Tl.reason == "sl") & (Tl.day_end_r > 0)],
                          ["cost turned a gross winner into a loser", "right side, stopped out before the day proved it"],
                          "wrong side (price at the forced exit is against the trade)")
    Tl["lossR"] = Tl.r * wgt
    q3 = Tl.groupby(["brain", "why"]).agg(trades=("r", "size"), lossR=("lossR", "sum")).reset_index()
    q3["share_of_brain_losses"] = q3.lossR / q3.groupby("brain").lossR.transform("sum")
    L.append(md(q3.set_index(["brain", "why"])) + "\n")
    Ta = T[T.day >= sw_start]
    cst = (Ta.cost_r * Ta.w * Ta.brain.map(W)).groupby(Ta.brain).sum()
    L.append("Total cost paid in the window (R, v1.2 units): " + ", ".join(f"{b} {v:.1f}" for b, v in cst.items()) +
             f"; net TRIAD-3 total {X.TRIAD.sum():+.1f}R.\n")

    L.append("### Q4 — losing days although gold moved strongly (range ≥ 1.5 × D1 ATR)\n")
    side_exp = (T.side * T.w * T.brain.map(W)).groupby(T.day).sum()
    X["net_side"] = np.sign(side_exp.reindex(X.index).fillna(0.0))
    X["day_dir"] = np.sign(X.move_rel)
    strong = X[X.range_rel >= 1.5]
    s_l = strong[strong.TRIAD < 0]
    L.append(f"Strong days {len(strong)} (TRIAD {strong.TRIAD.sum():+.1f}R); of them losing {len(s_l)} ({s_l.TRIAD.sum():+.1f}R). "
             f"On those losing strong days the book's net side was AGAINST the day's close-to-open move on {(s_l.net_side == -s_l.day_dir).mean():.0%}, "
             f"and the day was a chop shape (trendness < 0.33) on {(s_l.trendness < 0.33).mean():.0%}.\n")
    L.append(md(s_l.sort_values("TRIAD")[["TRIAD", "LEVELS", "TREND", "SWARM", "range_rel", "move_rel", "trendness", "net_side"]].head(12)) + "\n")

    L.append("### Q5 — real yields\nNot on disk (no FRED/Treasury series in the project). Needs a download of DFII10 / DGS10 / T10YIE "
             "(publication time = next business day) → deferred to the data inventory (F0-04/05).\n")

    # ================= F0-03 DIRML audit
    L.append("## F0-03 DIRML audit (proxy book: |forecast| > 3 × cost, side = sign, 60-min hold, R = (side·y2 − cost)/6)\n")
    h = pd.read_parquet(LAB + "dirml_preds_lvl1_bag5.parquet", columns=["market", "t0", "pred", "y2", "cost_r"])
    f26 = pd.read_parquet(LAB + "dirml_final_2026_preds.parquet", columns=["market", "t0", "pred_f1", "y2", "cost_r"]).rename(columns={"pred_f1": "pred"})
    Dm = pd.concat([h.assign(src="OOS 2019–25 (lvl1 bag5)"), f26.assign(src="2026 final (read once)")], ignore_index=True)
    Dm = Dm[np.isfinite(Dm.pred) & np.isfinite(Dm.y2) & np.isfinite(Dm.cost_r)]
    Dm["t"] = pd.to_datetime(Dm.t0, utc=True)
    S = Dm[Dm.pred.abs() > 3 * Dm.cost_r].copy()
    S["side"] = np.sign(S.pred); S["R"] = (S.side * S.y2 - S.cost_r) / 6.0; S["R2"] = (S.side * S.y2 - 2 * S.cost_r) / 6.0
    S["gross"] = S.y2 / 6.0
    S["day"] = day[np.clip(idx.searchsorted(S.t), 0, len(idx) - 1)]
    S = S[(S.day >= pd.Timestamp("2019-01-01").date()) & (S.day <= END)]
    S["year"] = pd.DatetimeIndex(S.t).year
    yr = S.groupby(["year"]).agg(trades=("R", "size"), R=("R", "mean"), R_cost2=("R2", "mean"), total=("R", "sum"),
                                 long_share=("side", lambda s: (s > 0).mean()))
    plc = []
    for _ in range(200):
        sd = RNG.choice([-1.0, 1.0], len(S))
        plc.append(pd.Series(sd * S.gross.to_numpy() - S.cost_r.to_numpy() / 6.0, index=S.year.to_numpy()).groupby(level=0).sum())
    yr["placebo_q95_total"] = pd.concat(plc, axis=1).quantile(0.95, axis=1)
    L.append("### By year (all 7 markets)\n" + md(yr) + "\n")
    mk = S.groupby(["market"]).agg(trades=("R", "size"), R=("R", "mean"), total=("R", "sum"))
    L.append("### By market (2019–2026)\n" + md(mk) + "\n")
    L.append("Lab caveat (dirml_review.md): with a 1.2 bp commission on every index the 2022–25 net turns negative (−0.061 V); "
             "gold's cost is known (FxPro Raw), the indices' FxPro commission must be confirmed before any index result is trusted.\n")
    dm = S.groupby("day").R.sum().reindex(days).fillna(0.0)
    dg = S[S.market == "XAUUSD"].groupby("day").R.sum().reindex(days).fillna(0.0)
    B["DIRML"] = dm; B["DIRML_GOLD"] = dg
    rows = []
    for lab, lo, col in (("TRIAD-2 vs DIRML 2019–26", "2019-01-01", "TRIAD2"), ("TRIAD-3 vs DIRML 2025-04→", "2025-04-01", "TRIAD")):
        Z = B[B.index >= pd.Timestamp(lo).date()]
        lose = Z[col] < 0; top = Z[col] >= Z[col].quantile(0.9)
        for dcol in ("DIRML", "DIRML_GOLD"):
            rows.append(dict(set=lab, book=dcol, corr=Z[col].corr(Z[dcol]),
                             corr_TRIAD_losing_days=Z.loc[lose, col].corr(Z.loc[lose, dcol]),
                             corr_high_vol_days=Z.loc[G.loc[Z.index, "vol_q"].isin(["Q4", "Q5 wild"]), col].corr(
                                 Z.loc[G.loc[Z.index, "vol_q"].isin(["Q4", "Q5 wild"]), dcol]),
                             R_on_TRIAD_losing=Z.loc[lose, dcol].sum(), R_on_TRIAD_top10pct=Z.loc[top, dcol].sum(),
                             R_total=Z[dcol].sum(),
                             profit_coverage=Z.loc[lose & (Z[dcol] > 0), dcol].sum() / Z.loc[Z[dcol] > 0, dcol].sum()))
    L.append("### Does DIRML earn where TRIAD loses? (Q6)\n" + pd.DataFrame(rows).set_index(["set", "book"]).to_markdown(floatfmt=".3f") + "\n")
    Z = B[B.index >= sw_start].join(G[["vol_q"]])
    Z["bucket"] = X.bucket.reindex(Z.index).fillna("0 no TRIAD trade")
    L.append("DIRML (all markets) by TRIAD-3 day bucket:\n\n" + md(Z.groupby("bucket").agg(days=("DIRML", "size"), DIRML=("DIRML", "sum"),
                                                                                          DIRML_GOLD=("DIRML_GOLD", "sum"))) + "\n")

    # ================= Q7 combined
    L.append("## Q7 — TRIAD + DIRML at fixed weights (DIRML scaled to 0.25 / 0.5 of TRIAD's daily vol; weights fixed, not tuned)\n")
    rows = {}
    for lab, lo, hi, col in (("2019–21", "2019-01-01", "2021-12-31", "TRIAD2"), ("2022–23", "2022-01-01", "2023-12-31", "TRIAD2"),
                             ("2024–25", "2024-01-01", "2025-12-31", "TRIAD2"), ("2026", "2026-01-01", "2026-12-31", "TRIAD")):
        Z = B[(B.index >= pd.Timestamp(lo).date()) & (B.index <= pd.Timestamp(hi).date())]
        rows[(lab, "TRIAD")] = stats(Z[col])
        for kk in (0.25, 0.5):
            k = kk * Z[col].std() / Z.DIRML.std()
            rows[(lab, f"+DIRML {kk}")] = stats(Z[col] + k * Z.DIRML)
    L.append(md(pd.DataFrame(rows).T[["total", "sharpe", "maxDD", "ret_dd", "worst_day", "ES5", "pos_days", "top20_share", "days_to_50pct"]]) + "\n")
    L.append("Note: 2019–23 TRIAD-2 = LEVELS + TREND only (TREND lost those years); 2026 = all three brains.\n")

    (OUT / "reports" / "final" / "TRIAD_V3_OPPORTUNITY_AUDIT_numbers.md").write_text("\n".join(L), encoding="utf-8")
    B.to_parquet(OUT / "portfolio" / "attribution" / "triad_daily_2019_2026.parquet")
    T.to_parquet(OUT / "portfolio" / "attribution" / "triad_trades_2019_2026.parquet")
    print("done", flush=True)


main()
