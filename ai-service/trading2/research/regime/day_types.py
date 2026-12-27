"""Day-type study (descriptive; not a strategy test, does not use the 15-trial budget).

Q1  What share of days are TREND / RANGE / WHIPSAW / MIXED, old regime (2016-2023) vs recent
    (2024-01 .. 2026-06)? Persistence from one day to the next? How much of the total movement
    comes from trend days?
Q2  Can the type / direction / size of the REST of the day be known early, at checkpoints
    10:00, 13:00 and 16:00 server time, from gold + other markets + the news calendar?
    Walk-forward, monthly retrain, expanding window from 2016; test months 2018-01 .. 2026-06.
    Shuffled-label placebo (5 seeds). Feature-set ablation: gold only / + drivers / + news.

Trading day = server date, bars 01:00 <= t < 23:00 (entries are forbidden 23:00-01:00).
Definitions (fixed before looking at results):
    eff       = |close - open| / (high - low)              directional efficiency, 0..1
    rel_range = (high - low) / mean(range of previous 20 days)
    TREND     eff >= 0.6
    WHIPSAW   eff <  0.3 and rel_range >= 1.2              large range, ends near the middle
    RANGE     eff <  0.3 and rel_range <  1.2
    MIXED     otherwise
Rest-of-day targets at checkpoint T (price P_T = last close before T):
    y_trend = eff_rest >= 0.6, y_up = close_23 > P_T, y_big = range_rest / mean(prev 20 rest ranges) >= 1
HOLDOUT (>= 2026-07-01) is never loaded.
Writes research/regime/out/day_types.csv, day_features.parquet, predict_*.csv, day_types.txt
"""
from __future__ import annotations

import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path.insert(0, "research")
from engine.config import PERIODS  # noqa: E402
from engine.data import news_events  # noqa: E402
from engine.drivers import load_driver  # noqa: E402

warnings.filterwarnings("ignore")
OUT = "research/regime/out"
END = PERIODS["RECENT"][1]
DAY_A, DAY_B = 60, 23 * 60                    # minutes of day
CHECKS = {"10:00": 600, "13:00": 780, "16:00": 960}
DRIVERS = ["DXY", "EURUSD", "USDJPY", "SILVER", "USSPX500", "USNDAQ100"]
lines: list[str] = []


def say(s=""):
    print(s, flush=True)
    lines.append(str(s))


# ------------------------------------------------------------------ gold daily table
def gold_days() -> tuple[pd.DataFrame, pd.DataFrame]:
    m = pd.read_parquet("data/processed/gold_m1.parquet", columns=["open", "high", "low", "close"])
    m = m[m.index <= END]
    mod = m.index.hour * 60 + m.index.minute
    m = m[(mod >= DAY_A) & (mod < DAY_B)].copy()
    m["mod"] = m.index.hour * 60 + m.index.minute
    m["day"] = m.index.normalize()
    d = m.groupby("day").agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"),
                             n=("close", "size"))
    d = d[d["n"] >= 600]                       # drop half days
    d["rng"] = d["h"] - d["l"]
    d["eff"] = (d["c"] - d["o"]).abs() / d["rng"]
    d["rng20"] = d["rng"].rolling(20, min_periods=10).mean().shift(1)
    d["rel_range"] = d["rng"] / d["rng20"]
    d["type"] = np.select([d["eff"] >= 0.6, (d["eff"] < 0.3) & (d["rel_range"] >= 1.2), d["eff"] < 0.3],
                          ["TREND", "WHIPSAW", "RANGE"], "MIXED")
    d.loc[d["rng20"].isna(), "type"] = np.nan
    return d, m


def describe(d: pd.DataFrame):
    say("=== Q1 day types (server day 01:00-23:00)")
    d = d.dropna(subset=["type"]).copy()
    d["period"] = np.where(d.index <= PERIODS["DEV"][1], "OLD 2016-23", "RECENT 2024-26H1")
    d["year"] = d.index.year
    t = pd.crosstab(d["year"], d["type"], normalize="index").mul(100).round(1)
    t["days"] = d.groupby("year").size()
    t["mean_range_$"] = d.groupby("year")["rng"].mean().round(1)
    say(t.to_string())
    p = pd.crosstab(d["period"], d["type"], normalize="index").mul(100).round(1)
    say("\nshare by period (%)")
    say(p.to_string())
    # movement share: |close-open| summed by type
    mv = d.assign(mv=(d["c"] - d["o"]).abs() / d["rng20"]).groupby(["period", "type"])["mv"].sum()
    say("\nshare of total |open->close| movement (ATR units) by type (%)")
    say((mv / mv.groupby(level=0).sum() * 100).round(1).unstack().to_string())
    # persistence
    d["prev"] = d["type"].shift(1)
    for per, g in d.groupby("period"):
        say(f"\npersistence, {per}: P(today type | yesterday type) in %")
        say(pd.crosstab(g["prev"], g["type"], normalize="index").mul(100).round(1).to_string())
    # concentration: how much of the absolute daily movement comes from the top 10% days
    for per, g in d.groupby("period"):
        x = ((g["c"] - g["o"]).abs() / g["rng20"]).sort_values(ascending=False)
        say(f"{per}: top 10% days carry {x.head(int(len(x) * 0.1)).sum() / x.sum() * 100:.1f}% of |open->close| movement")
    d[["o", "h", "l", "c", "rng", "eff", "rel_range", "type"]].to_csv(f"{OUT}/day_types.csv")


# ------------------------------------------------------------------ features at checkpoints
def snap(series: pd.Series, times: pd.DatetimeIndex, tol_min: int = 120) -> np.ndarray:
    """Last value at or before each time (strictly before when times are bar opens), NaN if stale."""
    s = series.dropna()
    idx = s.index.searchsorted(times, side="right") - 1
    ok = idx >= 0
    out = np.full(len(times), np.nan)
    st = s.index.to_numpy()
    v = s.to_numpy()
    good = ok.copy()
    good[ok] = (times.to_numpy()[ok] - st[idx[ok]]) <= np.timedelta64(tol_min, "m")
    out[good] = v[idx[good]]
    return out


def features(d: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    days = d.dropna(subset=["type"]).index
    dd = d.loc[days]
    prev = d.shift(1).loc[days]
    news = news_events()
    news = news[news["cat"] == "A"]
    gvz = pd.read_csv("D:/trading_senior/tmp/fred/GVZCLS.csv", parse_dates=["observation_date"])
    gvz = gvz.set_index("observation_date")["GVZCLS"].astype(float)
    gvz_prev = snap(gvz, days - pd.Timedelta(minutes=1), tol_min=60 * 24 * 5)   # value of the previous US close
    gvz_rank = snap(gvz.rolling(250, min_periods=100).rank(pct=True), days - pd.Timedelta(minutes=1), 60 * 24 * 5)
    drv = {s: load_driver(s, start="2015-12-01", end=END)["close"] for s in DRIVERS}
    drv_days = {}
    for s, ser in drv.items():
        close23 = pd.Series(snap(ser, d.index + pd.Timedelta(hours=23)), index=d.index)
        scale = close23.diff().abs().rolling(20, min_periods=10).mean().shift(1)
        drv_days[s] = (ser, close23.shift(1).loc[days].to_numpy(), scale.loc[days].to_numpy())
    rows = []
    close = m["close"]
    hi, lo = m["high"], m["low"]
    mday = m["day"].to_numpy()
    mmod = m["mod"].to_numpy()
    for name, T in CHECKS.items():
        before = mmod < T
        g_b = m[before].groupby("day")
        g_a = m[~before].groupby("day")
        sofar = pd.DataFrame({"o": g_b["open"].first(), "h": g_b["high"].max(), "l": g_b["low"].min(),
                              "p": g_b["close"].last()}).reindex(days)
        rest = pd.DataFrame({"h": g_a["high"].max(), "l": g_a["low"].min(), "c": g_a["close"].last()}).reindex(days)
        rest["h"] = np.maximum(rest["h"], sofar["p"])
        rest["l"] = np.minimum(rest["l"], sofar["p"])
        rr = rest["h"] - rest["l"]
        rr20 = pd.Series(rr.to_numpy(), index=days).rolling(20, min_periods=10).mean().shift(1)
        a20 = dd["rng20"]
        f = pd.DataFrame(index=days)
        f["check"] = name
        # --- targets
        f["y_trend"] = ((rest["c"] - sofar["p"]).abs() / rr >= 0.6).astype(float)
        f["y_up"] = (rest["c"] > sofar["p"]).astype(float)
        f["y_big"] = (rr / rr20 >= 1.0).astype(float)
        f["rest_move_atr"] = (rest["c"] - sofar["p"]) / a20
        # --- gold (known at T)
        r_s = sofar["h"] - sofar["l"]
        f["g_ret"] = (sofar["p"] - sofar["o"]) / a20
        f["g_eff"] = (sofar["p"] - sofar["o"]).abs() / r_s
        f["g_rng"] = r_s / a20
        f["g_pos"] = (sofar["p"] - sofar["l"]) / r_s
        f["g_gap"] = (sofar["o"] - prev["c"]) / a20
        f["g_prev_ret"] = (prev["c"] - prev["o"]) / a20
        f["g_prev_eff"] = prev["eff"]
        f["g_prev_rel"] = prev["rel_range"]
        f["g_vol_trend"] = d["rng"].rolling(5).mean().shift(1).loc[days] / a20
        f["g_ret5d"] = (prev["c"] - d["c"].shift(6).loc[days]) / a20
        f["dow"] = days.dayofweek
        f["gvz"] = gvz_prev
        f["gvz_rank"] = gvz_rank
        # --- drivers: move since previous day close, in units of their own 20-day mean |daily move|
        tT = days + pd.Timedelta(minutes=T)
        for s, (ser, c_prev, sc) in drv_days.items():
            f[f"x_{s}"] = (snap(ser, tT) - c_prev) / sc
        f["x_gold_vs_dxy"] = f["g_ret"] + f["x_DXY"]            # >0: gold up more than the dollar explains
        f["x_gold_vs_silver"] = f["g_ret"] - f["x_SILVER"]
        f["x_risk"] = f[["x_USSPX500", "x_USNDAQ100"]].mean(axis=1)
        # --- news (scheduled, known in advance)
        nt = news["t"]
        cnt_rest, cnt_before = [], []
        for dy in days:
            a = dy + pd.Timedelta(minutes=T)
            b = dy + pd.Timedelta(minutes=DAY_B)
            cnt_rest.append(((nt >= a) & (nt < b)).sum())
            cnt_before.append(((nt >= dy) & (nt < a)).sum())
        f["n_newsA_rest"] = cnt_rest
        f["n_newsA_before"] = cnt_before
        rows.append(f)
    F = pd.concat(rows)
    F.index.name = "day"
    return F


GOLD = ["g_ret", "g_eff", "g_rng", "g_pos", "g_gap", "g_prev_ret", "g_prev_eff", "g_prev_rel", "g_vol_trend",
        "g_ret5d", "dow", "gvz", "gvz_rank"]
DRV = [f"x_{s}" for s in DRIVERS] + ["x_gold_vs_dxy", "x_gold_vs_silver", "x_risk"]
NEWS = ["n_newsA_rest", "n_newsA_before"]
SIGNED = ["g_ret", "g_gap", "g_prev_ret", "g_ret5d"] + DRV      # flipped by the sign of g_ret for y_trend


# ------------------------------------------------------------------ walk-forward prediction
def walk(F: pd.DataFrame, target: str, cols: list[str], model: str, shuffle_seed=None) -> pd.DataFrame:
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    import lightgbm as lgb
    F = F.dropna(subset=[target]).sort_index()
    X = F[cols].astype(float)
    y = F[target].to_numpy()
    months = pd.date_range("2018-01-01", END, freq="MS")
    out = []
    rng = np.random.default_rng(shuffle_seed)
    for a in months:
        b = a + pd.offsets.MonthBegin(1)
        tr = F.index < a - pd.Timedelta(days=1)
        te = (F.index >= a) & (F.index < b)
        if te.sum() == 0:
            continue
        ytr = y[tr].copy()
        if shuffle_seed is not None:
            ytr = rng.permutation(ytr)
        if model == "lr":
            mdl = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
        else:
            mdl = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=60,
                                     subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, n_jobs=4,
                                     random_state=7)
        mdl.fit(X[tr], ytr)
        out.append(pd.DataFrame({"p": mdl.predict_proba(X[te])[:, 1], "y": y[te]}, index=F.index[te]))
    return pd.concat(out)


def auc_ci(o: pd.DataFrame, n_boot=500, seed=1):
    from sklearn.metrics import roc_auc_score
    if o["y"].nunique() < 2:
        return np.nan, np.nan, np.nan
    a = roc_auc_score(o["y"], o["p"])
    rng = np.random.default_rng(seed)
    n = len(o)
    bs = []
    yv, pv = o["y"].to_numpy(), o["p"].to_numpy()
    for _ in range(n_boot):
        st = rng.integers(0, n, n // 5 + 1)                  # 5-day blocks
        ix = (st[:, None] + np.arange(5)).ravel() % n
        if len(np.unique(yv[ix])) > 1:
            bs.append(roc_auc_score(yv[ix], pv[ix]))
    return a, np.quantile(bs, 0.05), np.quantile(bs, 0.95)


def predict(F: pd.DataFrame):
    say("\n=== Q2 early predictability of the rest of the day (walk-forward, monthly retrain)")
    say("AUC [90% day-block CI]; OLD-OOS = 2018-2023, RECENT = 2024-01..2026-06; placebo = shuffled labels (5 seeds)")
    res = []
    for chk in CHECKS:
        Fc = F[F["check"] == chk].copy()
        for target in ("y_trend", "y_up", "y_big"):
            G = Fc.copy()
            if target == "y_trend":           # direction-free target: use |.| of signed features
                for c in SIGNED:
                    G[c] = G[c].abs()
            for fs_name, cols in (("gold", GOLD), ("gold+drv", GOLD + DRV), ("gold+drv+news", GOLD + DRV + NEWS)):
                for model in ("lr", "lgb"):
                    o = walk(G, target, cols, model)
                    for per, msk in (("OLD-OOS", o.index <= PERIODS["DEV"][1]), ("RECENT", o.index > PERIODS["DEV"][1])):
                        a, lo, hi = auc_ci(o[msk])
                        res.append({"check": chk, "target": target, "features": fs_name, "model": model, "period": per,
                                    "auc": a, "lo": lo, "hi": hi, "base": o[msk]["y"].mean(), "n": int(msk.sum())})
                    o.assign(check=chk, target=target, features=fs_name, model=model).to_parquet(
                        f"{OUT}/pred_{chk.replace(':', '')}_{target}_{fs_name}_{model}.parquet")
            # placebo on the richest set, LR
            for seed in range(5):
                o = walk(G, target, GOLD + DRV + NEWS, "lr", shuffle_seed=seed)
                for per, msk in (("OLD-OOS", o.index <= PERIODS["DEV"][1]), ("RECENT", o.index > PERIODS["DEV"][1])):
                    a, _, _ = auc_ci(o[msk], n_boot=1)
                    res.append({"check": chk, "target": target, "features": "placebo", "model": f"lr_s{seed}",
                                "period": per, "auc": a, "base": o[msk]["y"].mean(), "n": int(msk.sum())})
            say(f"  {chk} {target} done")
    R = pd.DataFrame(res)
    R.to_csv(f"{OUT}/predict_auc.csv", index=False)
    real = R[R["features"] != "placebo"]
    pl = R[R["features"] == "placebo"].groupby(["check", "target", "period"])["auc"].agg(["mean", "max"])
    piv = real.pivot_table(index=["check", "target", "features", "model"], columns="period",
                           values=["auc", "lo", "hi"]).round(3)
    say(piv.to_string())
    say("\nplacebo AUC (shuffled labels): mean / max of 5 seeds")
    say(pl.round(3).unstack().to_string())
    say("\nbase rates (share of positive labels)")
    say(real.groupby(["check", "target", "period"])["base"].first().round(3).unstack().to_string())


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    d, m = gold_days()
    assert d.index.max() <= END
    describe(d)
    fp = f"{OUT}/day_features.parquet"
    if os.path.exists(fp):
        F = pd.read_parquet(fp)
    else:
        F = features(d, m)
        F.to_parquet(fp)
    say(f"\nfeatures: {F.shape}, {time.time()-t0:.0f}s")
    predict(F)
    say(f"\ntotal {time.time()-t0:.0f}s")
    open(f"{OUT}/day_types.txt", "w", encoding="utf-8").write("\n".join(lines))


if __name__ == "__main__":
    main()
