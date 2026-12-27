"""ORACLE-INFO (research_v3/experiments/registered/ORACLE-INFO.md): do cross-market features separate hindsight winners?
BASE vs CROSS, pooled LightGBM, quarterly walk-forward on the previous 12 months, 3 seeds, scored 2020-2025. No lockbox.
usage: python scripts/oracle_info.py
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.metrics import roc_auc_score

sys.path.insert(0, "scripts")
import uni_models as UM  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
LAB = "C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/"
END = pd.Timestamp("2026-01-01", tz="UTC")
OUT = config.ROOT / "research_v3/experiments/ORACLE-INFO_results.md"
MIN = 60_000_000_000


def series():
    """name -> (bar close times ns, close, high, low)"""
    S = {}
    for s in ("EURUSD", "USDJPY", "XAGUSD"):
        b = load_bars(s)                                   # dev part only (ends before the lockbox start)
        S[s] = (b.index.as_unit("ns").asi8 + MIN, b.close.to_numpy(float), b.high.to_numpy(float), b.low.to_numpy(float))
    d = pd.read_parquet(config.DATA / "processed/drivers/DXY_M1.parquet").close.dropna()
    d = d[d.index < pd.Timestamp("2026-01-10", tz="UTC")]
    S["DXY"] = (d.index.as_unit("ns").asi8 + MIN, d.to_numpy(float), d.to_numpy(float), d.to_numpy(float))
    for mk in ("US500", "NAS100", "US30"):
        b = pd.read_parquet(LAB + f"dirml_dev_5m_{mk}_rawclock.parquet")
        b = b[pd.to_datetime(b.close_utc, utc=True) < pd.Timestamp("2026-01-10", tz="UTC")]
        S[mk] = (pd.to_datetime(b.close_utc, utc=True).astype("int64").to_numpy(), b.close.to_numpy(float),
                 b.high.to_numpy(float), b.low.to_numpy(float))
    return S


def cross_feats(R, S):
    T = R.sig_close.dt.as_unit("ns").astype("int64").to_numpy(); s = R.side.to_numpy()
    F = {}
    for nm, (tc, c, h, l) in S.items():
        k0 = np.searchsorted(tc, T, side="right") - 1
        ok = (k0 >= 0) & (T - tc[np.maximum(k0, 0)] <= 10 * MIN)          # stale > 10 min = closed -> NaN
        c0 = np.where(ok, c[np.maximum(k0, 0)], np.nan)
        # scale: mean |60-min log return| over the previous ~5 trading days (hourly samples, shifted)
        hs = pd.Series(c, index=pd.to_datetime(tc, utc=True)).resample("1h").last().dropna()
        sc = np.log(hs).diff().abs().rolling(120, min_periods=60).mean().shift(1)
        ks = np.searchsorted(sc.index.as_unit("ns").asi8, T, side="right") - 1
        scale = np.where(ks >= 0, sc.to_numpy()[np.maximum(ks, 0)], np.nan)
        for m in (5, 15, 60, 240):
            km = np.searchsorted(tc, T - m * MIN, side="right") - 1
            cm = np.where(km >= 0, c[np.maximum(km, 0)], np.nan)
            F[f"x_{nm}_r{m}"] = s * np.log(c0 / cm) / scale
        ti = pd.to_datetime(tc, utc=True)
        hi_r = pd.Series(h, index=ti).rolling("60min").max().to_numpy(); lo_r = pd.Series(l, index=ti).rolling("60min").min().to_numpy()
        hi = np.where(ok, hi_r[np.maximum(k0, 0)], np.nan); lo = np.where(ok, lo_r[np.maximum(k0, 0)], np.nan)
        F[f"x_{nm}_rng60"] = np.log(hi / lo) / scale
        print("cross", nm, f"coverage {np.isfinite(F[f'x_{nm}_r60']).mean():.2f}", flush=True)
    X = pd.DataFrame(F, index=R.index)
    X["x_div_silver"] = R.m60_a.to_numpy() - X.x_XAGUSD_r60
    X["x_div_dxy"] = R.m60_a.to_numpy() + X.x_DXY_r60
    return X


def oracle(R):
    ny = R.entry_time.dt.tz_convert("America/New_York")
    Z = R[["r_S10_N", "td"]].assign(hr=ny.dt.floor("h")).dropna(subset=["r_S10_N"])
    H = Z.sort_values("r_S10_N", ascending=False).drop_duplicates("hr")
    H["rk"] = H.groupby("td").cumcount()
    y = np.zeros(len(R), np.int8); y[R.index.get_indexer(H.index[H.rk < 10])] = 1
    return y


def main():
    t0 = time.time()
    R = pd.read_parquet(P / "uni_rows.parquet")
    Fm = pd.read_parquet(P / "uni_fam.parquet")
    for f in UM.SIXF:
        R[f"f_{f}"] = R.i.isin(Fm.i[Fm.family == f]).astype(np.int8)
    g = Fm.sort_values("i").drop_duplicates("i")[["i", "trig", "lgroup", "bbefore"]]
    R = R.merge(g, on="i", how="left"); R["with_trigger"] = (R.side == R.trig).astype(np.int8)
    R = R[(~R.news_block.to_numpy()) & (R.entry_time < END)].reset_index(drop=True)
    R["td"] = (R.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    R["q"] = R.entry_time.dt.tz_convert(None).dt.to_period("Q")
    R["ORC"] = oracle(R); R["y"] = R.r_S10_N.clip(-1.2, 4.0)
    X = cross_feats(R, series())
    R = pd.concat([R, X], axis=1)
    BASE = UM.FEAT; CROSS = UM.FEAT + list(X.columns)
    print("rows", len(R), "ORC rate", R.ORC.mean().round(4), f"{time.time() - t0:.0f}s", flush=True)

    quarters = pd.period_range("2020Q1", "2025Q4", freq="Q")
    xi = R.x_S10_N.to_numpy(); ei = R.entry_idx.to_numpy(); okr = np.isfinite(R.y.to_numpy())
    preds = {k: np.full(len(R), np.nan) for k in ("B_orc", "B_r", "C_orc", "C_r")}
    for Q in quarters:
        te = (R.q == Q).to_numpy() & okr
        start = Q.start_time.tz_localize("UTC")
        first = ei[(R.entry_time >= start).to_numpy()].min()
        tr = (R.entry_time >= start - pd.DateOffset(months=12)).to_numpy() & (R.entry_time < start).to_numpy() & okr & (xi < first)
        for tag, feats in (("B", BASE), ("C", CROSS)):
            po, pr = np.zeros(te.sum()), np.zeros(te.sum())
            for seed in (0, 1, 2):
                po += LGBMClassifier(**PARAMS, random_state=seed).fit(R.loc[tr, feats], R.ORC[tr]).predict_proba(R.loc[te, feats])[:, 1] / 3
                pr += LGBMRegressor(**PARAMS, random_state=seed).fit(R.loc[tr, feats], R.y[tr]).predict(R.loc[te, feats]) / 3
            preds[f"{tag}_orc"][te] = po; preds[f"{tag}_r"][te] = pr
        print(Q, "done", f"{time.time() - t0:.0f}s", flush=True)
    for k, v in preds.items():
        R[k] = v
    R[["i", "side", "entry_idx", "td", "session", "ORC", "r_S10_N", "r_S10_T1"] + list(preds)].to_parquet(P / "oracle_info_scores.parquet")

    rows = []
    E = R[np.isfinite(R.B_r)].copy(); E["year"] = [d.year for d in E.td]
    for y, G in E.groupby("year"):
        row = {"year": y, "rows": len(G)}
        for tag in ("B", "C"):
            row[f"{tag} AUC ORC"] = roc_auc_score(G.ORC, G[f"{tag}_orc"])
            row[f"{tag} AUC WIN"] = roc_auc_score(G.r_S10_T1 > 0, G[f"{tag}_r"])
            rk = G.groupby(["td", "session"])
            a = rk[f"{tag}_r"].rank(); b = rk.r_S10_N.rank()
            tmp = pd.DataFrame({"a": a, "b": b, "k": G.groupby(["td", "session"]).ngroup()})
            row[f"{tag} rank IC"] = tmp.groupby("k").apply(lambda t: t.a.corr(t.b) if len(t) > 5 else np.nan).mean()
            top = G.sort_values(f"{tag}_r", ascending=False).drop_duplicates("entry_idx")
            top = top[top.groupby(["td", "session"]).cumcount() < 3]
            row[f"{tag} top3 R S10_N"] = top.r_S10_N.mean(); row[f"{tag} top3 R S10_T1"] = top.r_S10_T1.mean()
        rows.append(row)
    Y = pd.DataFrame(rows)
    ok = all((Y.set_index("year").loc[y, "C rank IC"] > Y.set_index("year").loc[y, "B rank IC"])
             and (Y.set_index("year").loc[y, "C top3 R S10_N"] > Y.set_index("year").loc[y, "B top3 R S10_N"])
             and (Y.set_index("year").loc[y, "C AUC ORC"] - Y.set_index("year").loc[y, "B AUC ORC"] >= 0.01) for y in (2024, 2025))
    md = ["# ORACLE-INFO results\n", "Spec: research_v3/experiments/registered/ORACLE-INFO.md\n", Y.round(4).to_markdown(index=False),
          f"\n## Registered decision\n\nCross-market information **{'USEFUL -> goes into UNI-2' if ok else 'NOT useful (not added)'}**\n"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 30)
    print(Y.round(4).to_string(index=False)); print("USEFUL" if ok else "NOT useful")


if __name__ == "__main__":
    main()
