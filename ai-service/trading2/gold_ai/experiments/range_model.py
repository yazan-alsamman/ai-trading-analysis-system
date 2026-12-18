"""Range engine v1: features + monthly-retrained LightGBM, then the result alone and next to the zones engine.

Fewer trades than zones (~350 a year), so the windows are 12 and 24 months and the trees are smaller.
Run: python -m gold_ai.experiments.range_model -> gold_ai/datasets/range_v1/preds.parquet, reports/range_v1.txt
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..data.bars import build_tf, load_m1
from ..labeling.sampler import prepare_bars
from ..settings import REPORTS
from .range_build import day_vwap
from .zones_build import DATASETS, KEY, PURPOSE
from .zones_detail import stats
from .zones_model import take
from .zones_trend import slope_at

WINDOWS, THRS = (12, 24), (0.0, 0.1)
PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=7, min_data_in_leaf=30, feature_fraction=0.8,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=7)
ROUNDS = 200
PERIODS = {"2018-2023": ("2018-01", "2023-12"), "2024-2025H1": ("2024-01", "2025-06"),
           "2025H2-2026/11": ("2025-07", "2026-11"), "last12m": ("2025-11", "2026-11")}


def features(tr: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    k = tr["k"].to_numpy()
    s = tr["side"].to_numpy().astype(float)
    a = tr["atr"].to_numpy()
    c = b["close"].to_numpy(np.float64)
    vw = day_vwap(b)
    f = pd.DataFrame(index=tr.index)
    f["stretch_ext"] = s * (tr["vwap"] - tr["ext"]).to_numpy() / a
    f["dev_now"] = s * (vw[k] - c[k]) / a
    f["risk_atr"] = tr["risk"] / a
    f["rew_r"] = (tr["tgt"] - tr["fill"]).abs() / tr["risk"]
    f["floored"] = tr["floored"].astype(int)
    if "er6" in tr:
        f["er6"] = tr["er6"]
    g = b.groupby("tday")
    dopen = g["open"].transform("first").to_numpy()
    dhi, dlo = g["high"].cummax().to_numpy(), g["low"].cummin().to_numpy()
    path = pd.Series(np.abs(np.diff(c, prepend=c[0]))).groupby(b["tday"].to_numpy()).cumsum().to_numpy()
    f["day_er"] = np.abs(c[k] - dopen[k]) / np.maximum(path[k], 1e-9)
    above = np.sign(c - vw)
    cross = pd.Series((above != np.roll(above, 1)).astype(int)).groupby(b["tday"].to_numpy()).cumsum().to_numpy()
    f["vwap_crosses"] = cross[k]
    drng = g.agg(hi=("high", "max"), lo=("low", "min"))
    atr_d = (drng.hi - drng.lo).rolling(20, min_periods=5).mean().shift(1).reindex(b["tday"]).to_numpy()
    f["day_rng"] = (dhi[k] - dlo[k]) / atr_d[k]
    f["day_move"] = s * (c[k] - dopen[k]) / atr_d[k]
    f["atr_ratio"] = a * 24 / atr_d[k]
    for n in (15, 60, 240):
        f[f"ret{n}"] = s * (c[k] - c[np.maximum(k - n, 0)]) / a
    h1 = b["close"].resample("1h").last().dropna()
    h4 = build_tf(b[["open", "high", "low", "close", "tick_volume", "spread_f", "srv"]], "H4")
    f["slope_h1"] = s * slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"]) / a
    f["slope_h4"] = s * slope_at(h4["close"], pd.DatetimeIndex(h4["avail_utc"]), 50, 6, tr["t_dec"]) / a
    tv = pd.Series(b["tick_volume"].to_numpy(np.float64)).rolling(15, min_periods=1).sum()
    f["tv_surge"] = (tv / tv.rolling(1440, min_periods=60).mean()).to_numpy()[k]
    f["ny_mod"] = b["ny_mod"].to_numpy()[k]
    f["tdow"] = b["tdow"].to_numpy()[k]
    f["n_today"] = tr.groupby("tday").cumcount().to_numpy()
    return f


def main(name: str = "v1") -> None:
    OUT = DATASETS / f"range_{name}"
    tr = pd.read_parquet(OUT / "trades.parquet").sort_values("j").reset_index(drop=True)
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (range features)"))
    X = features(tr, b)
    y = tr["r"].clip(-1.2, 3.0)
    tr["month"] = pd.to_datetime(tr["tday"]).dt.to_period("M")
    tr["exit_ns"] = b.index.as_unit("ns").asi8[tr["xi"].to_numpy()]
    months = sorted(tr["month"].unique())
    for W in WINDOWS:
        p = pd.Series(np.nan, index=tr.index)
        for M in months:
            if M < months[0] + W:
                continue
            start_ns = pd.Timestamp(M.start_time).tz_localize("America/New_York").tz_convert("UTC").value
            trm = (tr["month"] >= M - W) & (tr["month"] < M) & (tr["exit_ns"] < start_ns)
            tem = tr["month"] == M
            if trm.sum() < 150 or not tem.any():
                continue
            p[tem] = lgb.train(PARAMS, lgb.Dataset(X[trm], y[trm]), ROUNDS).predict(X[tem])
        tr[f"pred_w{W}"] = p
    tr = pd.concat([tr, X.add_prefix("f_")], axis=1)
    tr.to_parquet(OUT / "preds.parquet")

    tr["tday"] = pd.to_datetime(tr["tday"])
    allday = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    z = pd.read_parquet(DATASETS / "zones_v2" / "manage.parquet")
    zk = z[take(z, ((z.pred_w6 > 0.1) & (z.side * z.slope_h1 > 0)).to_numpy())]
    zd = zk.groupby(pd.to_datetime(zk.tday))["r_base"].sum()
    lines, rows = [], []
    for pol, pick in [("no model", np.ones(len(tr), bool))] + [
            (f"W{W} thr{t}", (tr[f"pred_w{W}"] > t).to_numpy()) for W in WINDOWS for t in THRS]:
        k = tr[take(tr, pick)]
        for pn, (a_, z_) in PERIODS.items():
            q = k[(k.month >= pd.Period(a_)) & (k.month <= pd.Period(z_))]
            days = allday[(allday >= pd.Period(a_).start_time) & (allday <= pd.Period(z_).end_time)]
            st = stats(q, days)
            dr = q.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
            dz = zd.reindex(days, fill_value=0.0)
            st["sharpe"] = dr.mean() / dr.std() * np.sqrt(252) if dr.std() > 0 else np.nan
            st["corr_zones"] = dr.corr(dz)
            st["R_on_zone_loss_days"] = dr[dz < 0].sum()
            st["R_on_zone_win_days"] = dr[dz > 0].sum()
            comb = dr + dz
            st["combo_total"] = comb.sum()
            st["combo_sharpe"] = comb.mean() / comb.std() * np.sqrt(252)
            st["zones_sharpe"] = dz.mean() / dz.std() * np.sqrt(252)
            rows.append({"policy": pol, "period": pn, **st})
        yr = k[k.month >= pd.Period("2018-01")].groupby(k.tday.dt.year)["r"].agg(["size", "mean", "sum"])
        lines.append(f"{pol}: by year\n{yr.round(3).to_string()}\n")
    R = pd.DataFrame(rows)
    cols = ["policy", "period", "trades", "R_trade", "total_R", "sharpe", "pos_days", "max_dd", "corr_zones",
            "R_on_zone_loss_days", "R_on_zone_win_days", "zones_sharpe", "combo_total", "combo_sharpe"]
    for W in WINDOWS:
        ok = tr[f"pred_w{W}"].notna()
        ic = tr[ok].groupby("month").apply(lambda d: d[f"pred_w{W}"].corr(d["r"], method="spearman"), include_groups=False)
        lines.append(f"W{W} monthly IC mean {ic.mean():.4f}, positive months {(ic > 0).mean():.2f}")
    txt = R[cols].round(3).to_string() + "\n\n" + "\n".join(lines)
    (REPORTS / f"range_{name}.txt").write_text(txt, encoding="utf-8")
    R.to_csv(REPORTS / "range_v1_summary.csv", index=False)
    print(txt)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "v1")
