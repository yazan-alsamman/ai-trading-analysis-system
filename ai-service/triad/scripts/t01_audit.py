"""T01-AUDIT (research_v3/experiments/registered/T01-AUDIT.md): DIRML costs, book LOMO, entry delay, long bias, states.
Writes research_v3/tracks/dirml_evolution/T01_AUDIT_results.md. Descriptive + the registered continue/stop gate."""
import hashlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402

ROOT = config.ROOT / "research_v3"
LAB = "C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/"
IDX = ["US30", "US500", "NAS100", "GER40", "UK100", "JP225"]
SUBSETS = {"ALL": None, "GOLD": ["XAUUSD"], "US-IDX": ["US30", "US500", "NAS100"], "NONUS-IDX": ["GER40", "UK100", "JP225"]}
PERIODS = [("2019–21", 2019, 2021), ("2022–23", 2022, 2023), ("2024–25", 2024, 2025), ("2026 (known)", 2026, 2026)]
RNG = np.random.default_rng(20261202)
L = []


def daily_sharpe(d):
    return d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan


def retdd(d):
    eq = d.cumsum(); dd = (eq - eq.cummax()).min()
    return eq.iloc[-1] / -dd if dd < 0 else np.nan


def main():
    D = load(); idx = D["idx"]; day = pd.Series(pd.to_datetime(D["day"])).dt.date.to_numpy()
    h = pd.read_parquet(LAB + "dirml_preds_lvl1_bag5.parquet", columns=["market", "t0", "V", "pred", "y2", "cost_r"])
    f = pd.read_parquet(LAB + "dirml_final_2026_preds.parquet", columns=["market", "t0", "V", "pred_f1", "y2", "cost_r"]).rename(columns={"pred_f1": "pred"})
    A = pd.concat([h, f], ignore_index=True)
    A = A[np.isfinite(A.pred) & np.isfinite(A.y2) & np.isfinite(A.cost_r) & (A.V > 0)]
    S = A[A.pred.abs() > 3 * A.cost_r].copy().reset_index(drop=True)
    S["t"] = pd.to_datetime(S.t0, utc=True); S["year"] = S.t.dt.year; S["side"] = np.sign(S.pred)
    S["day"] = day[np.clip(idx.searchsorted(S.t), 0, len(idx) - 1)]
    S = S[(S.year >= 2019) & (S.t < pd.Timestamp("2026-11-06", tz="UTC"))].reset_index(drop=True)

    # price at t0 for every index row (lab 5-min bars) → commission scenarios in V
    S["px"] = np.nan
    for mk in IDX:
        b = pd.read_parquet(LAB + f"dirml_dev_5m_{mk}_rawclock.parquet", columns=["ts_utc", "open"])
        ts = pd.to_datetime(b.ts_utc, utc=True).astype("int64").to_numpy(); o = b.open.to_numpy(float)
        m = (S.market == mk).to_numpy()
        j = np.clip(np.searchsorted(ts, S.loc[m, "t0"].to_numpy(), side="right") - 1, 0, len(ts) - 1)
        S.loc[m, "px"] = o[j]
    isidx = S.market.isin(IDX).to_numpy()
    S["add_S1"] = np.where(isidx, 2 * 1.2 / S.V, 0.0)                              # 1.2 bp per side, in V
    S["add_S2"] = np.where(isidx, 2 * 3.5 / S.px * 1e4 / S.V, 0.0)                 # $3.5 per contract per side
    for sc in ("S0", "S1", "S2"):
        add = 0.0 if sc == "S0" else S[f"add_{sc}"]
        S[f"R_{sc}"] = (S.side * S.y2 - S.cost_r - add) / 6.0
    S["gross"] = S.side * S.y2 / 6.0
    L.append("# T01-AUDIT — results\n")
    L.append(f"Spec: research_v3/experiments/registered/T01-AUDIT.md. Script sha256 {hashlib.sha256(open(__file__, 'rb').read()).hexdigest()[:16]}. "
             f"Book rows 2019 → 2026-11-05: {len(S)}. 2026 = known history (lab read it once).\n")
    L.append("Median added cost per trade (R): " + ", ".join(
        f"{mk} S1 {S.loc[S.market == mk, 'add_S1'].median() / 6:.3f} / S2 {S.loc[S.market == mk, 'add_S2'].median() / 6:.3f}" for mk in IDX) +
        f"; median lab cost (R) {(S.cost_r / 6).median():.3f}.\n")

    # ---------- A: cost scenarios by subset and period
    L.append("## A — cost scenarios (mean R per trade; total R in brackets)\n")
    rows = []
    for sub, mks in SUBSETS.items():
        g0 = S if mks is None else S[S.market.isin(mks)]
        for sc in ("S0", "S1", "S2"):
            r = {"subset": sub, "costs": sc}
            for lab, lo, hi in PERIODS:
                g = g0[(g0.year >= lo) & (g0.year <= hi)]
                r[lab] = f"{g[f'R_{sc}'].mean():+.3f} ({g[f'R_{sc}'].sum():+.0f}, n {len(g)})"
            rows.append(r)
    L.append(pd.DataFrame(rows).to_markdown(index=False) + "\n")

    # ---------- TRIAD daily
    B = pd.read_parquet(ROOT / "portfolio/attribution/triad_daily_2019_2026.parquet")
    tri = B.TRIAD

    def book_stats(g, col):
        d = g.groupby("day")[col].sum().reindex(tri.index).fillna(0.0)
        k = 0.5 * tri.std() / d.std() if d.std() > 0 else 0.0
        return dict(total=d.sum(), corr_TRIAD=d.corr(tri), sharpe_alone=daily_sharpe(d), TRIAD_sharpe=daily_sharpe(tri),
                    combined_sharpe=daily_sharpe(tri + k * d), TRIAD_retdd=retdd(tri), combined_retdd=retdd(tri + k * d))

    # ---------- B: book-level LOMO
    L.append("## B — book-level leave-one-market-out (2019 → 2026-11-05; DIRML at 0.5 × TRIAD daily vol)\n")
    mk_list = [m for m in S.market.value_counts().index if (S.market == m).sum() >= 100]
    rows = []
    for sc in ("S0", "S1"):
        rows.append(dict(costs=sc, dropped="none", **book_stats(S, f"R_{sc}")))
        for m in mk_list:
            rows.append(dict(costs=sc, dropped=m, **book_stats(S[S.market != m], f"R_{sc}")))
    L.append(pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f") + "\n")

    # ---------- C: entry delay
    L.append("## C — entry delay (own M1 opens; 60-min hold from the actual entry)\n")
    srcs = {"XAUUSD": D["bars"], "NAS100": load_bars("NAS100", allow_lockbox=True),
            "US500": pd.read_parquet(config.DATA / "processed/drivers/USSPX500_M1.parquet")}
    rows = []
    for mk, bars in srcs.items():
        g = S[S.market == mk]
        ts = bars.index.as_unit("ns").asi8; o = bars.open.to_numpy(float)
        t0 = g.t0.to_numpy().astype("int64")

        def px_at(t):
            j = np.searchsorted(ts, t, side="left")
            ok = (j < len(ts)) & (np.abs(ts[np.clip(j, 0, len(ts) - 1)] - t) <= 60_000_000_000)
            return np.where(ok, o[np.clip(j, 0, len(ts) - 1)], np.nan)
        out = {}
        for k in (0, 1, 5):
            p0 = px_at(t0 + k * 60_000_000_000); p1 = px_at(t0 + (k + 60) * 60_000_000_000)
            out[k] = (p1 / p0 - 1) * 1e4 / g.V.to_numpy()
        ok = np.isfinite(out[0]) & np.isfinite(out[5]) & np.isfinite(out[1])
        valid = np.corrcoef(out[0][ok], g.y2.to_numpy()[ok])[0, 1] if ok.sum() > 10 else np.nan
        sd = g.side.to_numpy()[ok]
        gr = {k: float(np.mean(sd * out[k][ok]) / 6) for k in out}
        rows.append(dict(market=mk, rows=int(ok.sum()), corr_with_lab_y2=valid, gross_t0=gr[0], gross_1min=gr[1], gross_5min=gr[5],
                         kept_5min=gr[5] / gr[0] if gr[0] > 0 else np.nan, lab_gross=float(g.gross.to_numpy()[ok].mean())))
    C = pd.DataFrame(rows)
    L.append(C.to_markdown(index=False, floatfmt=".3f") + "\nValid only where corr_with_lab_y2 ≥ 0.95 (registered).\n")

    # ---------- D: long bias
    L.append("## D — long bias (S1 costs)\n")
    S["R_long_only"] = (S.y2 - S.cost_r - S.add_S1) / 6.0
    rows = []
    for (sub, mks) in SUBSETS.items():
        g0 = S if mks is None else S[S.market.isin(mks)]
        for lab, lo, hi in PERIODS:
            g = g0[(g0.year >= lo) & (g0.year <= hi)]
            if len(g) == 0:
                continue
            gross = (g.y2 / 6).to_numpy(); cost = ((g.cost_r + g.add_S1) / 6).to_numpy()
            plc = [float((RNG.choice([-1.0, 1.0], len(g)) * gross - cost).sum()) for _ in range(200)]
            rows.append(dict(subset=sub, period=lab, n=len(g), long_share=(g.side > 0).mean(), R_long=g.loc[g.side > 0, "R_S1"].mean(),
                             R_short=g.loc[g.side < 0, "R_S1"].mean(), total=g.R_S1.sum(), always_long_total=g.R_long_only.sum(),
                             random_side_q95=np.quantile(plc, 0.95)))
    Dt = pd.DataFrame(rows)
    L.append(Dt.to_markdown(index=False, floatfmt=".3f") + "\n")

    # ---------- E: states
    L.append("## E — states (S1, all markets; descriptive)\n")
    ny = S.t.dt.tz_convert("America/New_York").dt.hour
    S["session"] = np.select([(ny >= 18) | (ny < 2), ny < 8], ["Asia 18–02", "London 02–08"], "NY 08–17")
    g = D["bars"].groupby(day).agg(h=("high", "max"), l=("low", "min"))
    rng_ = (g.h - g.l); rq = pd.qcut((rng_ / rng_.rolling(20).mean().shift(1)).rank(method="first"), 5, labels=["Q1 quiet", "Q2", "Q3", "Q4", "Q5 wild"])
    S["gold_vol"] = rq.reindex(S.day).to_numpy()
    T = pd.read_parquet(ROOT / "datasets/point_in_time/treasury_yields.parquet")
    dr = T.real10.diff() * 100; z = (dr - dr.rolling(250, min_periods=120).mean().shift(1)) / dr.rolling(250, min_periods=120).std().shift(1)
    pub = T.publication_time.dt.as_unit("ns").astype("int64").to_numpy(); zz = z.to_numpy()
    j = np.searchsorted(pub, S.t.dt.as_unit("ns").astype("int64").to_numpy(), side="right") - 1
    S["ry_shock"] = np.where(j >= 0, np.where(np.abs(zz[np.clip(j, 0, len(zz) - 1)]) > 1.5, "last published |z|>1.5", "last published |z|≤1.5"), "n/a")
    for col in ("session", "gold_vol", "ry_shock"):
        t = S.groupby(col, observed=True).agg(n=("R_S1", "size"), R=("R_S1", "mean"), total=("R_S1", "sum"), gross=("gross", "mean"))
        L.append(f"By {col}:\n\n{t.to_markdown(floatfmt='.3f')}\n")

    # ---------- gate
    L.append("## Gate (registered): S1, per subset\n")
    res = []
    for sub, mks in SUBSETS.items():
        g0 = S if mks is None else S[S.market.isin(mks)]
        per_ok = all(g0[(g0.year >= lo) & (g0.year <= hi)].R_S1.mean() > 0 for _, lo, hi in PERIODS[:3])
        dev = g0[g0.year <= 2025]
        gross = (dev.y2 / 6).to_numpy(); cost = ((dev.cost_r + dev.add_S1) / 6).to_numpy()
        q95 = np.quantile([float((RNG.choice([-1.0, 1.0], len(dev)) * gross - cost).sum()) for _ in range(200)], 0.95)
        bs = book_stats(g0, "R_S1")
        cv = C[C.market.isin(mks if mks else C.market)]
        cv = cv[cv.corr_with_lab_y2 >= 0.95]
        delay_ok = bool((cv.kept_5min >= 0.5).all()) if len(cv) else None
        ok = per_ok and dev.R_S1.sum() > q95 and bs["corr_TRIAD"] <= 0.10 and (delay_ok is not False)
        res.append(dict(subset=sub, periods_positive=per_ok, total_2019_25=dev.R_S1.sum(), placebo_q95=q95, corr_TRIAD=bs["corr_TRIAD"],
                        delay_ok=delay_ok, PASS=ok))
    L.append(pd.DataFrame(res).to_markdown(index=False, floatfmt=".3f") + "\n")
    out = ROOT / "tracks/dirml_evolution/T01_AUDIT_results.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


main()
