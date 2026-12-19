"""Two follow-up checks on DEV (run after study.py):

1. Geometry sensitivity: gross lift vs matched random entries for bracket sizes
   0.5 / 1.0 / 2.0 x ATR14(M15) (symmetric, 180 bars). -> out/geometry_lift.csv
2. Meta-labeling informativeness: does a filter trained on the generator's candidates
   find more than a filter trained on random-time entries with the same geometry and the
   same context features? LightGBM, train 2016-2021, test 2022-2023 (1-day embargo).
   -> out/informativeness.txt
"""
import sys
import time

sys.path.insert(0, "research/design/generator")
import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from generators import _anchored_vwap, build_ctx, dedup, level_arrays  # noqa: E402
from label import _arrays, label  # noqa: E402
from study import summarize  # noqa: E402

OUT = "research/design/generator/out"


def geometry(ctx, c, r, ndays):
    res = []
    for mult in (0.5, 2.0):
        A = _arrays(ctx, "zero")
        lc = label(ctx, c, "zero", sl_mult=mult, tp_mult=mult, A=A)
        lr = label(ctx, r, "zero", sl_mult=mult, tp_mult=mult, A=A)
        cc = c.assign(r_g=lc["r"].to_numpy(), win_g=(lc["r"] > 0).astype(float).to_numpy())
        rr = r.assign(r_g=lr["r"].to_numpy(), win_g=(lr["r"] > 0).astype(float).to_numpy())
        s, _ = summarize(cc, rr, ["setup"], ndays)
        res.append(s[["setup", "n", "win_g%", "lift_g", "t_lift_g", "yrs_pos"]].assign(mult=mult))
    base = pd.read_csv(f"{OUT}/setup_stats.csv")[["setup", "n", "win_g%", "lift_g", "t_lift_g", "yrs_pos"]].assign(mult=1.0)
    out = pd.concat([base] + res).pivot_table(index="setup", columns="mult", values=["lift_g", "t_lift_g"])
    out.columns = [f"{a}_{b}" for a, b in out.columns]
    out.sort_values("lift_g_1.0", ascending=False).to_csv(f"{OUT}/geometry_lift.csv", float_format="%.4f")
    return out


def context_features(ctx, pos, side):
    """Generic causal context at the close of bar pos, side-adjusted where directional."""
    m = ctx.m
    c, h, lo = m["close"].to_numpy(), m["high"].to_numpy(), m["low"].to_numpy()
    a = m["atr15"].to_numpy()
    f = {}
    ap = a[pos]
    for k in (5, 15, 60, 240):
        f[f"ret{k}"] = side * (c[pos] - c[np.maximum(pos - k, 0)]) / ap
    f["atr15_d"] = ap / m["atr_d"].to_numpy()[pos]
    a_day = pd.Series(a).rolling(1440, min_periods=200).mean().to_numpy()
    f["atr15_rel"] = ap / a_day[pos]
    f["cost_r"] = (m["spread_px"].to_numpy()[pos] + 0.07) / ap
    f["hour"] = m["mod"].to_numpy()[pos] / 60
    f["dow"] = m["dow"].to_numpy()[pos]
    L = level_arrays(ctx)
    for nm in ("pdh", "pdl", "do", "asiah", "asial", "pwh", "pwl"):
        f[f"d_{nm}"] = np.clip(side * (c[pos] - L[nm][pos]) / ap, -20, 20)
    vw, _ = _anchored_vwap(ctx, 60, 1380)
    f["d_vwap"] = np.clip(side * (c[pos] - vw[pos]) / ap, -20, 20)
    day = m.index.normalize().to_numpy()
    dh = pd.Series(h).groupby(day).cummax().to_numpy()
    dl = pd.Series(lo).groupby(day).cummin().to_numpy()
    rp = (c[pos] - dl[pos]) / np.maximum(dh[pos] - dl[pos], 1e-9)
    f["day_rpos"] = np.where(side > 0, rp, 1 - rp)
    f["round_dist"] = side * (np.mod(c[pos] + 2.5, 5.0) - 2.5) / ap
    f["side"] = side
    return pd.DataFrame(f)


def fit_eval(X, y, t, extra_cat=None, label_r=None):
    tr = t < np.datetime64("2022-01-01")
    te = t >= np.datetime64("2022-01-02")
    params = dict(n_estimators=300, learning_rate=0.03, num_leaves=31, min_child_samples=400,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, n_jobs=3, verbose=-1)
    mdl = lgb.LGBMClassifier(**params)
    mdl.fit(X[tr], y[tr], categorical_feature=extra_cat or "auto")
    p = mdl.predict_proba(X[te])[:, 1]
    auc = roc_auc_score(y[te], p)
    out = {"n_train": int(tr.sum()), "n_test": int(te.sum()), "auc": auc, "base_rate": y[te].mean()}
    if label_r is not None:
        r = label_r[te]
        for q in (0.5, 0.8, 0.95, 0.99):
            thr = np.quantile(p, q)
            sel = p >= thr
            out[f"top{int(round((1 - q) * 100))}%_win"] = (r[sel] > 0).mean()
            out[f"top{int(round((1 - q) * 100))}%_expR"] = r[sel].mean()
        out["all_expR"] = r.mean()
    return out


def informativeness(ctx, c, r):
    lines = []
    rng = np.random.default_rng(3)
    dd = dedup(c)
    dd = dd.iloc[np.sort(rng.choice(len(dd), size=min(300_000, len(dd)), replace=False))].reset_index(drop=True)
    rr = r.iloc[np.sort(rng.choice(len(r), size=min(300_000, len(r)), replace=False))].reset_index(drop=True)
    res = {}
    for nm, d in (("random", rr), ("candidates", dd)):
        X = context_features(ctx, d["pos"].to_numpy(), d["side"].to_numpy())
        t = d["t"].to_numpy()
        for tgt, col in (("gross", "r_g"), ("net", "r")):
            y = (d[col].to_numpy() > 0).astype(int)
            res[(nm, "context", tgt)] = fit_eval(X, y, t, label_r=d["r"].to_numpy())
        if nm == "candidates":
            X2 = X.copy()
            X2["setup"] = pd.Categorical(d["setup"])
            X2["n_conf"] = d["ev_n_conf"].to_numpy()
            for tgt, col in (("gross", "r_g"), ("net", "r")):
                y = (d[col].to_numpy() > 0).astype(int)
                res[(nm, "context+setup", tgt)] = fit_eval(X2, y, t, extra_cat=["setup"], label_r=d["r"].to_numpy())
        print(nm, "done", flush=True)
    df = pd.DataFrame(res).T
    lines.append(df.to_string(float_format=lambda x: f"{x:.4f}"))
    txt = "\n".join(lines)
    with open(f"{OUT}/informativeness.txt", "w") as fh:
        fh.write(txt)
    print(txt)


def main():
    t0 = time.time()
    ctx = build_ctx()
    ndays = ctx.m.index.normalize().nunique()
    c = pd.read_parquet(f"{OUT}/candidates_dev.parquet")
    r = pd.read_parquet(f"{OUT}/random_dev.parquet")
    c, r = c[c["traded"]].reset_index(drop=True), r[r["traded"]].reset_index(drop=True)
    if "geo" in sys.argv:
        g = geometry(ctx, c, r, ndays)
        print(g.head(25).to_string(float_format=lambda x: f"{x:.3f}"))
        print(f"geometry {time.time() - t0:.0f}s", flush=True)
    if "info" in sys.argv:
        informativeness(ctx, c, r)
        print(f"info {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
