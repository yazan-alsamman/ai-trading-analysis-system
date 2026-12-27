"""T03-DIRML-TRIADSTYLE (research_v3/experiments/registered/T03-DIRML-TRIADSTYLE.md). Research only; the forward recorder
is not touched. Writes research_v3/tracks/dirml_evolution/T03_results.md.
usage: python scripts/t03_dirml_triadstyle.py [--smoke]"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402

LAB = "C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/"
OUT = config.ROOT / "research_v3/tracks/dirml_evolution"
CACHE = config.DATA / "processed"
IDX_TRADED = ["US30", "US500", "NAS100", "GER40", "UK100"]
NO_TRADE = ["JP225"]
FXMAP = {"GER40": ("EURUSD", "mul"), "UK100": ("GBPUSD", "mul")}
PARAMS = dict(objective="regression", n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=2000,
              colsample_bytree=0.8, subsample=0.8, subsample_freq=1, reg_lambda=1.0, n_jobs=8, verbose=-1)   # lab dirml.PARAMS
SEEDS = (20261124, 20261125, 20261126)
K = 2
STEP = 30 * 60 * 10**9
DAYNS = 86400 * 10**9
SMOKE = "--smoke" in sys.argv
PERIODS = [("2019–21", 2019, 2021), ("2022–23", 2022, 2023), ("2024–25", 2024, 2025)]
FEATS = ["last1", "sum2", "sum4", "sum8", "sum16", "day_so_far", "prev_day", "hks20", "hks1", "v_ratio", "abs_last", "max_abs4",
         "cost_r", "news_in", "since_news", "slot", "weekday", "mkt", "XAUUSD_last1", "XAUUSD_sum4", "US500_last1", "US500_sum4",
         "d_pdh", "d_pdl", "d_5dh", "d_5dl", "d_dhi", "d_dlo", "d_dopen"]


def table():
    T = pd.read_parquet(LAB + "dirml_dev_table_two_lvl_rawclock.parquet")
    T = T[np.isfinite(T.y2) & (T.V > 0)].reset_index(drop=True)
    T["t"] = pd.to_datetime(T.t0, utc=True)
    T["add"] = 0.0
    for mk in IDX_TRADED:
        b = pd.read_parquet(LAB + f"dirml_dev_5m_{mk}_rawclock.parquet", columns=["ts_utc", "open"])
        ts = pd.to_datetime(b.ts_utc, utc=True).astype("int64").to_numpy(); m = (T.market == mk).to_numpy()
        j = np.clip(np.searchsorted(ts, T.t0.to_numpy()[m], side="right") - 1, 0, len(ts) - 1)
        px = b.open.to_numpy(float)[j]; usd = np.ones(m.sum())
        if mk in FXMAP:
            fx = load_bars(FXMAP[mk][0]).close                       # no lockbox needed (<= 2025)
            k = np.clip(fx.index.as_unit("ns").asi8.searchsorted(T.t0.to_numpy()[m], side="right") - 1, 0, len(fx) - 1)
            usd = fx.to_numpy()[k]
        T.loc[m, "add"] = 2 * 1.5 / (px * usd) * 1e4 / T.V.to_numpy()[m]
    T["ctot"] = T.cost_r + T["add"]
    T["traded"] = ~T.market.isin(NO_TRADE)
    D = load(); idx = D["idx"]; day = pd.Series(pd.to_datetime(D["day"])).dt.date.to_numpy()
    T["day"] = day[np.clip(idx.searchsorted(T.t), 0, len(idx) - 1)]
    T["m"] = T.t.dt.tz_convert(None).dt.to_period("M")
    T["year"] = T.t.dt.year
    return T


# ------------------------------------------------------------------ models
def fit_pred(Xtr, ytr, Xte):
    p = np.zeros(len(Xte))
    for s in SEEDS:
        p += LGBMRegressor(**PARAMS, random_state=s).fit(Xtr, ytr, categorical_feature=["mkt"]).predict(Xte) / len(SEEDS)
    return p


def two_sides(T, rows):
    X = pd.concat([T.loc[rows, FEATS + ["add"]].assign(side=1), T.loc[rows, FEATS + ["add"]].assign(side=-1)], ignore_index=True)
    y2, c = T.y2.to_numpy()[rows], T.ctot.to_numpy()[rows]
    y = np.clip(np.r_[y2 - c, -y2 - c], -8, 8)
    return X, y


def schedule(T, kind):
    """yield (train_rows, test_rows) for yearly expanding (Y) or monthly trailing 12 months (M); purged by 1 day."""
    t0 = T.t0.to_numpy()
    if kind == "Y":
        for yr in (range(2019, 2020) if SMOKE else range(2019, 2026)):
            start = pd.Timestamp(f"{yr}-01-01", tz="UTC").value
            yield np.flatnonzero(t0 + 2 * STEP < start - DAYNS), np.flatnonzero(T.year.to_numpy() == yr)
    else:
        months = pd.period_range("2019-01", "2019-02" if SMOKE else "2025-12", freq="M")
        for M in months:
            start = M.start_time.tz_localize("UTC").value
            tr = (T.m >= M - 12).to_numpy() & (t0 + 2 * STEP < start - DAYNS)
            yield np.flatnonzero(tr), np.flatnonzero((T.m == M).to_numpy())


def scores(T, kind, label):
    f = CACHE / f"t03_{kind}_{label}{'_smoke' if SMOKE else ''}.parquet"
    if f.exists():
        return pd.read_parquet(f)
    out = []; t0 = time.time()
    for tr, te in schedule(T, kind):
        if label == "y2":
            p = fit_pred(T.loc[tr, FEATS], np.clip(T.y2.to_numpy()[tr], -8, 8), T.loc[te, FEATS])
            side, s = np.sign(p), np.abs(p) / T.ctot.to_numpy()[te]
        else:
            X, y = two_sides(T, tr)
            Xte, _ = two_sides(T, te)
            q = fit_pred(X, y, Xte); n = len(te)
            side = np.where(q[:n] >= q[n:], 1, -1); s = np.maximum(q[:n], q[n:])
        out.append(pd.DataFrame({"row": te, "side": side, "s": s}))
        print(f"{kind}/{label} {T.t.iloc[te[0]].date()} done {time.time() - t0:.0f}s", flush=True)
    P = pd.concat(out, ignore_index=True); P.to_parquet(f)
    return P


# ------------------------------------------------------------------ selection + gate
def topk(T, P, k):
    """TRIAD rule: per month, threshold from the previous 3 months' scores of traded rows -> k per day."""
    Z = P.merge(T[["m", "day", "traded"]], left_on="row", right_index=True)
    Z = Z[Z.traded & np.isfinite(Z.s)]
    months = sorted(Z.m.unique()); keep = []
    for i, M in enumerate(months):
        if i < 3:
            continue
        prev = Z[Z.m.isin(months[i - 3:i])]
        nd = prev.day.nunique()
        q = 1 - min(k * nd / len(prev), 1.0)
        cur = Z[Z.m == M]
        keep.append(cur[cur.s >= np.quantile(prev.s, q)])
    return pd.concat(keep)


def book(T, Z):
    B = T.loc[Z.row.to_numpy(), ["market", "day", "year", "y2", "ctot"]].assign(side=Z.side.to_numpy())
    B["R"] = (B.side * B.y2 - B.ctot) / 6
    return B[B.year.between(2019, 2025)]


def gate(B, tri, rng):
    per = {lab: B[B.year.between(a, b)].R.mean() for lab, a, b in PERIODS}
    q95 = np.quantile([float(((rng.choice([-1, 1], len(B)) * B.y2.to_numpy() - B.ctot.to_numpy()) / 6).sum()) for _ in range(200)], 0.95)
    d = B.groupby("day").R.sum().reindex(tri.index).fillna(0.0)
    corr = d.corr(tri)
    k = 0.5 * tri.std() / d.std() if d.std() > 0 else 0.0
    sh = lambda x: x.mean() / x.std() * np.sqrt(252)  # noqa: E731
    ok = all(v > 0 for v in per.values()) and B.R.sum() > q95 and corr <= 0.10
    ndays = B.day.nunique()
    return {"trades": len(B), "/day": len(B) / max(ndays, 1), **{f"R {k_}": v for k_, v in per.items()}, "total R": B.R.sum(),
            "t": B.R.mean() / (B.R.std() / np.sqrt(len(B))), "placebo q95": q95, "corr TRIAD": corr, "Sharpe alone": sh(d),
            "TRIAD Sharpe": sh(tri), "TRIAD + DIRML(0.5 vol) Sharpe": sh(tri + k * d), "GATE": "PASS" if ok else "FAIL"}


def main():
    T = table()
    print("table", len(T), "rows; traded", int(T.traded.sum()), flush=True)
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    tri = tri[(pd.Index(tri.index) >= pd.Timestamp("2019-01-01").date()) & (pd.Index(tri.index) <= pd.Timestamp("2025-12-31").date())]
    stored = pd.read_parquet(LAB + "dirml_preds_lvl1_bag5.parquet", columns=["market", "t0", "pred"])
    S = T[["market", "t0"]].reset_index().merge(stored, on=["market", "t0"], how="inner")
    PS = pd.DataFrame({"row": S["index"], "side": np.sign(S.pred), "s": S.pred.abs() / T.ctot.to_numpy()[S["index"]]})
    base_rows = S["index"][(S.pred.abs() > 3 * T.cost_r.to_numpy()[S["index"]]) & T.traded.to_numpy()[S["index"]]]
    BASE = PS[PS.row.isin(base_rows)]
    arms = {"BASE (cost rule)": book(T, BASE), "K-ONLY": book(T, topk(T, PS, K))}
    if SMOKE:
        for kind, label in (("Y", "net"), ("M", "y2"), ("M", "net")):
            P = scores(T, kind, label); print(kind, label, len(P), "rows scored; s quantiles", np.quantile(P.s, [.5, .9, .99]))
        return
    arms["NET"] = book(T, topk(T, scores(T, "Y", "net"), K))
    arms["ROLL"] = book(T, topk(T, scores(T, "M", "y2"), K))
    arms["ALL3"] = book(T, topk(T, scores(T, "M", "net"), K))
    info = {f"K-ONLY K={k}": book(T, topk(T, PS, k)) for k in (1, 3)}
    rng = np.random.default_rng(20261202)
    R = pd.DataFrame({n: gate(B, tri, rng) for n, B in arms.items()}).T
    I = pd.DataFrame({n: gate(B, tri, rng) for n, B in info.items()}).T
    bym = pd.DataFrame({n: B.groupby("market").R.sum() for n, B in arms.items()}).round(1)
    md = ["# T03-DIRML-TRIADSTYLE — results\n", "Spec: research_v3/experiments/registered/T03-DIRML-TRIADSTYLE.md (registered before the run). "
          "Costs = lab + S3 ($1.5/lot/deal); JP225 not traded; window 2019–2025.\n",
          "## Arms (registered gate)\n", R.to_markdown(floatfmt=".3f"), "\n## Information only: K-ONLY with K = 1 and 3\n", I.to_markdown(floatfmt=".3f"),
          "\n## Total R by market\n", bym.to_markdown()]
    OUT.joinpath("T03_results.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 30)
    print(R.round(3).to_string()); print(I.round(3).to_string()); print(bym.to_string())


if __name__ == "__main__":
    main()
