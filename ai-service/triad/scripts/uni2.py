"""UNI-2 (+ amendment A1) — research_v3/experiments/registered/UNI-2.md. Split management + day-trend layer (with news).
Stages are cached in data/processed/uni2_*.parquet.  usage: python scripts/uni2.py
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.metrics import roc_auc_score

sys.path.insert(0, "scripts")
import uni_book as UB  # noqa: E402
import uni_models as UM  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/UNI-2_results.md"
NY = "America/New_York"
SESS_START = {0: (-1, 18), 1: (0, 3), 2: (0, 8)}             # (day offset vs trading day, NY hour)
FIRST = pd.Period("2019-11", "M")
END = pd.Timestamp("2026-11-06", tz="UTC")
T0 = time.time()


def log(*a):
    print(*a, f"{time.time() - T0:.0f}s", flush=True)


# ------------------------------------------------------------------ A. split labels
def labels(bars, b, cal):
    f = P / "uni2_labels.parquet"
    if f.exists():
        return pd.read_parquet(f)
    R = pd.read_parquet(P / "uni_rows.parquet", columns=["i", "side", "sig_close", "A"])
    i = R.i.to_numpy()
    fe = day_end_utc(b["day"][i])
    nxt = next_news_utc(cal, pd.DatetimeIndex(R.sig_close)) - pd.Timedelta(minutes=5)
    force = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = R[["i", "side"]].copy()
    for nm, cap in (("SPLIT", None), ("SPLIT8", pd.Timedelta(hours=8))):
        fx = force if cap is None else force.where(force < pd.DatetimeIndex(R.sig_close) + cap, pd.DatetimeIndex(R.sig_close) + cap)
        o = pd.DataFrame({"ts": bars.index[i], "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": R.A.to_numpy(),
                          "tp_r": np.nan, "partial_r": 1.0, "partial_frac": 0.5, "be_trigger_r": 1.0, "be_offset_r": 0.05,
                          "force_exit_ts": fx})
        t = simulate(bars, o, COST)
        out[f"r_{nm}"] = t.r.to_numpy(); out[f"x_{nm}"] = t.exit_idx.to_numpy()
        log("label", nm, f"mean {np.nanmean(t.r):.3f} win {(t.r > 0).mean():.3f}")
    out.to_parquet(f)
    return out


# ------------------------------------------------------------------ B. day-trend layer
def news_table(cal, bars, A):
    ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].copy()
    ev["ts"] = ev.ts.dt.tz_convert("UTC"); ev = ev.sort_values("ts")
    z = np.full(len(ev), np.nan)
    for _, g in ev.groupby("event_id"):
        s = pd.Series(g.surprise.to_numpy(float), index=g.ts)
        sd = s.rolling("1095D", closed="left").std(); n = s.rolling("1095D", closed="left").count()
        z[ev.index.get_indexer(g.index)] = np.where(n.to_numpy() >= 6, s.to_numpy() / sd.to_numpy(), np.nan)
    ev["z"] = z
    idx = bars.index; c = bars.close.to_numpy()
    k0 = idx.searchsorted(ev.ts, side="left") - 1; k15 = idx.searchsorted(ev.ts + pd.Timedelta(minutes=15), side="left") - 1
    ok = (k0 >= 0) & (k15 < len(c))
    ev["mv15"] = np.where(ok, (c[np.clip(k15, 0, len(c) - 1)] - c[np.clip(k0, 0, len(c) - 1)]) / A[np.clip(k0, 0, len(c) - 1)], np.nan)
    return ev[["ts", "z", "mv15"]].reset_index(drop=True)


def day_layer(bars, b, cal):
    f = P / "uni2_day.parquet"
    if f.exists():
        return pd.read_parquet(f)
    idx = bars.index; o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close")); A = b["A"]
    tds = pd.Index(sorted(pd.read_parquet(P / "uni_rows.parquet", columns=["entry_time"]).entry_time
                          .dt.tz_convert(NY).add(pd.Timedelta(hours=6)).dt.date.unique()))
    rows = []
    for td in tds:
        end = pd.Timestamp(td).tz_localize(NY) + pd.Timedelta(hours=16, minutes=55)
        for se, (off, hr) in SESS_START.items():
            T = pd.Timestamp(td).tz_localize(NY) + pd.Timedelta(days=off, hours=hr)
            rows.append((td, se, T.tz_convert("UTC"), end.tz_convert("UTC"), (pd.Timestamp(td).tz_localize(NY) - pd.Timedelta(hours=6)).tz_convert("UTC")))
    D = pd.DataFrame(rows, columns=["td", "session", "T", "end", "dstart"])
    D["i0"] = idx.searchsorted(D["T"], side="left") - 1; D["ie"] = idx.searchsorted(D["end"], side="left") - 1
    # bug fix 2026-12-08: gap allowed 90 min, since ASIA 18:00 follows the 17:00-18:00 break
    D = D[(D.i0 > 300) & (D.ie > D.i0 + 30) & (D["T"] - idx[D.i0.to_numpy()] <= pd.Timedelta(minutes=90)) & np.isfinite(A[D.i0.to_numpy()])].reset_index(drop=True)
    i0, ie = D.i0.to_numpy(), D.ie.to_numpy()
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    CF = context_features(a, i0, np.ones(len(D), int))[intra5.CTX].reset_index(drop=True)
    D = pd.concat([D, CF], axis=1)
    rem_rng = np.array([h[x + 1:y + 1].max() - l[x + 1:y + 1].min() for x, y in zip(i0, ie)])
    rem_mv = c[ie] - o[i0 + 1]
    D["y_trend"] = ((np.abs(rem_mv) >= 0.5 * rem_rng) & (rem_rng >= 1.5 * A[i0])).astype(int)
    ds = idx.searchsorted(D.dstart, side="left")
    D["so_far_mv"] = (c[i0] - o[np.minimum(ds, len(o) - 1)]) / A[i0]
    D["so_far_rng"] = np.array([(h[s_:x + 1].max() - l[s_:x + 1].min()) if x >= s_ else 0.0 for s_, x in zip(ds, i0)]) / A[i0]
    nx = next_news_utc(cal, pd.DatetimeIndex(D["T"]))
    ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").drop_duplicates().sort_values().to_numpy()
    tn = lambda s: pd.DatetimeIndex(s).as_unit("ns").asi8  # noqa: E731
    evn = pd.DatetimeIndex(ev).as_unit("ns").asi8
    D["news_left"] = np.searchsorted(evn, tn(D.end), "right") - np.searchsorted(evn, tn(D["T"]), "right")
    D["session_f"] = D.session; D["wd"] = pd.DatetimeIndex(D["T"]).tz_convert(NY).weekday
    # amendment A1 news features
    N = news_table(cal, bars, A)
    nt = tn(N.ts); Tn = tn(D["T"]); Sn = tn(D.dstart)
    lo = np.searchsorted(nt, Sn, "left"); hi = np.searchsorted(nt, Tn, "left")
    D["news_so_far"] = hi - lo
    zmax, mv, amv, since = (np.full(len(D), np.nan) for _ in range(4))
    zz, m15 = np.abs(N.z.to_numpy()), N.mv15.to_numpy()
    for k, (a_, b_) in enumerate(zip(lo, hi)):
        if b_ > a_ and np.isfinite(zz[a_:b_]).any():
            j = a_ + int(np.nanargmax(zz[a_:b_]))
            if N.ts.iloc[j] + pd.Timedelta(minutes=15) <= D["T"].iloc[k]:
                zmax[k] = zz[j]; mv[k] = m15[j]; amv[k] = abs(m15[j]); since[k] = (Tn[k] - nt[j]) / 60e9
    D["news_zmax"], D["news_mv15"], D["news_amv15"], D["news_since"] = zmax, mv, amv, since
    D["m"] = pd.PeriodIndex(pd.DatetimeIndex(D["T"]).tz_convert(None), freq="M")
    BASEF = intra5.CTX + ["so_far_mv", "so_far_rng", "news_left", "session_f", "wd"]
    NEWSF = ["news_so_far", "news_zmax", "news_mv15", "news_amv15", "news_since"]
    prm = {**PARAMS, "min_child_samples": 50}
    for tag, feats in (("news", BASEF + NEWSF), ("nonews", BASEF)):
        p = np.full(len(D), np.nan)
        for M in pd.period_range("2018-02", "2026-11", freq="M"):
            te = (D.m == M).to_numpy(); ms = M.start_time.tz_localize("UTC")
            tr = ((D.m >= M - 24) & (D.m < M)).to_numpy() & (D.end < ms).to_numpy()
            if te.sum() == 0 or tr.sum() < 500:
                continue
            p[te] = np.mean([LGBMClassifier(**prm, random_state=s).fit(D.loc[tr, feats], D.y_trend[tr]).predict_proba(D.loc[te, feats])[:, 1]
                             for s in (0, 1, 2)], axis=0)
        D[f"dp_{tag}"] = p
        log("day layer", tag)
    # tercile vs previous 6 months of the same session
    for tag in ("news", "nonews"):
        t = np.full(len(D), np.nan)
        for se in (0, 1, 2):
            G = D[D.session == se]
            for M, cur in G.groupby("m"):
                prev = G[f"dp_{tag}"][(G.m >= M - 6) & (G.m < M)].dropna().to_numpy()
                if len(prev) < 60:
                    continue
                q1, q2 = np.quantile(prev, [1 / 3, 2 / 3])
                v = cur[f"dp_{tag}"].to_numpy()
                t[cur.index] = np.where(np.isnan(v), np.nan, np.where(v < q1, 0, np.where(v < q2, 1, 2)))
        D[f"terc_{tag}"] = t
    D = D.drop(columns=["T", "end", "dstart"]).assign(T=pd.DatetimeIndex(D["T"]))
    D.to_parquet(f)
    return D


# ------------------------------------------------------------------ C. candidate scores per arm
def scores(L, D, arm):
    f = P / f"uni2_scores_{arm}.parquet"
    if f.exists():
        return pd.read_parquet(f)
    T = UM.table(); out = []
    dp = {"SPLIT": None, "DAY": "dp_news", "NONEWS": "dp_nonews"}[arm]
    for g, X in T.items():
        X = X.merge(L, on=["i", "side"], how="left")
        X["td"] = (X.entry_time.dt.tz_convert(NY) + pd.Timedelta(hours=6)).dt.date
        feats = list(UM.FEAT)
        if dp:
            X = X.merge(D[["td", "session", dp]], on=["td", "session"], how="left"); feats.append(dp)
        r = X.r_SPLIT.to_numpy(float); ok = np.isfinite(r); xi = X.x_SPLIT.to_numpy(); ei = X.entry_idx.to_numpy()
        p = np.zeros(len(X)); n = np.zeros(len(X))
        for seed in UM.SEEDS:
            q = np.full(len(X), np.nan)
            for M in pd.period_range("2019-02", "2026-11", freq="M"):
                ms = M.start_time.tz_localize("UTC")
                te = (X.m == M).to_numpy() & ok
                if te.sum() == 0:
                    continue
                first = ei[(X.entry_time >= ms).to_numpy()].min()
                tr = ((X.m >= M - 12) & (X.m < M)).to_numpy() & ok & (xi < first)
                if dp:
                    tr &= np.isfinite(X[dp].to_numpy())
                if tr.sum() < 2000:
                    continue
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, feats], np.clip(r[tr], -1.2, 2.0)).predict(X.loc[te, feats])
            p += np.nan_to_num(q); n += np.isfinite(q)
        p = np.where(n > 0, p / np.maximum(n, 1), np.nan)
        out.append(pd.DataFrame({"group": g, "i": X.i, "side": X.side, "entry_idx": X.entry_idx, "entry_time": X.entry_time,
                                 "m": X.m.astype(str), "session": X.session, "td": X.td, "p": p, "r": r, "x": xi,
                                 "r8": X.r_SPLIT8.to_numpy(float), "x8": X.x_SPLIT8.to_numpy()}))
        log("scores", arm, g)
    S = pd.concat(out, ignore_index=True); S.to_parquet(f)
    return S


# ------------------------------------------------------------------ D. book with monthly re-choice
def book_k(Z, q, Kfun):
    Z = Z[Z.pct >= q].sort_values(["entry_idx", "pct"], ascending=[True, False]).drop_duplicates("entry_idx")
    keep = np.zeros(len(Z), bool); open_x = []; cnt = {}
    K = Kfun(Z)
    for k, (e, xx, td, se, kk) in enumerate(zip(Z.entry_idx.to_numpy(), Z.x.to_numpy(), Z.td.to_numpy(), Z.session.to_numpy(), K)):
        open_x = [v for v in open_x if v > e]
        if len(open_x) >= UB.MAXOPEN or cnt.get((td, se), 0) >= kk:
            continue
        keep[k] = True; open_x.append(xx); cnt[(td, se)] = cnt.get((td, se), 0) + 1
    return Z[keep]


def adaptive(S, D, look, terc=None, use8=False):
    S = S.copy()
    if use8:
        S["r"], S["x"] = S.r8, S.x8
    S = S[np.isfinite(S.pct) & np.isfinite(S.r)]
    if terc:
        S = S.merge(D[["td", "session", terc]], on=["td", "session"], how="left")
    S["M"] = pd.PeriodIndex(S.m, freq="M")
    days = pd.Index(sorted(S.td.unique()))
    tdM = pd.Series([pd.Timestamp(d).to_period("M") for d in days], index=days)
    books, logs = [], []
    for M in pd.period_range(FIRST, S.M.max(), freq="M"):
        lbd = days[((tdM >= M - look) & (tdM < M)).to_numpy()]
        hist = S[S.M.between(M - look, M - 1)]
        best, bs = (0.95, 3), -np.inf
        for q in UB.QS:
            for K in UB.KS:
                kf = (lambda Z, K=K: np.full(len(Z), K)) if not terc else \
                     (lambda Z, K=K: np.select([Z[terc].to_numpy() == 0, Z[terc].to_numpy() == 2], [1, K + 2], K))
                B = book_k(hist, q, kf)
                if len(lbd) == 0 or len(B) / len(lbd) < 1.0:
                    continue
                s = UB.daily(B, lbd); sh = s.mean() / s.std() if s.std() > 0 else -np.inf
                if sh > bs:
                    bs, best = sh, (q, K)
        q, K = best
        kf = (lambda Z: np.full(len(Z), K)) if not terc else (lambda Z: np.select([Z[terc].to_numpy() == 0, Z[terc].to_numpy() == 2], [1, K + 2], K))
        books.append(book_k(S[S.M == M], q, kf)); logs.append({"month": str(M), "q": q, "K": K})
    return pd.concat(books, ignore_index=True), pd.DataFrame(logs)


def yearly(B, days, tri, pool):
    rows = []
    for y in range(2020, 2027):
        dy = days[[d.year == y for d in days]]
        By = B[B.td.isin(dy)]; d = UB.daily(By, dy)
        m = UB.metrics(d, By)
        t = tri[[x.year == y for x in tri.index]]
        m["TRIAD Sharpe"] = UB.metrics(t)["Sharpe"]; m["TRIAD totR"] = t.sum(); m["vol-matched totR"] = d.sum() * t.std() / d.std()
        pl = UB.placebo(pool, By, dy, n=100 if y < 2024 else 200)
        m["placebo med"] = np.median(pl[:, 0]); m["placebo q95"] = np.quantile(pl[:, 0], 0.95)
        rows.append({"year": y, **m})
    return pd.DataFrame(rows)


def main():
    D0 = load(); bars = D0["bars"]; bars = bars[bars.index < END + pd.Timedelta(hours=30)]
    b = intra5.base(bars); cal = cal_mod.load_all()
    L = labels(bars, b, cal)
    D = day_layer(bars, b, cal)
    auc = []
    for y, G in D.assign(y=[d.year for d in D.td]).groupby("y"):
        G = G.dropna(subset=["dp_news", "dp_nonews"])
        if len(G) > 50 and G.y_trend.nunique() == 2:
            auc.append({"year": y, "n": len(G), "trend rate": G.y_trend.mean(), "AUC news": roc_auc_score(G.y_trend, G.dp_news),
                        "AUC nonews": roc_auc_score(G.y_trend, G.dp_nonews)})
    AUC = pd.DataFrame(auc); print(AUC.round(3).to_string(index=False), flush=True); log("layer AUC")
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    tri.index = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    arms = {}
    for arm in ("SPLIT", "DAY", "NONEWS"):
        S = UB.percentiles(scores(L, D, arm)); arms[arm] = S
    pool = arms["SPLIT"][np.isfinite(arms["SPLIT"].pct)].drop_duplicates("entry_idx")[["entry_idx", "td", "session", "r"]].dropna()
    days = pd.Index(sorted(pool.td.unique()))
    runs = {"U2-SPLIT": (arms["SPLIT"], 6, None, False), "U2-SPLIT+DAY (primary)": (arms["DAY"], 6, "terc_news", False),
            "info: U2-DAY-NONEWS": (arms["NONEWS"], 6, "terc_nonews", False), "info: SPLIT+DAY 12m lookback": (arms["DAY"], 12, "terc_news", False),
            "info: SPLIT+DAY runner 8h": (arms["DAY"], 6, "terc_news", True)}
    md = ["# UNI-2 results\n", "Spec: research_v3/experiments/registered/UNI-2.md (+ amendment A1).\n",
          "## Day-trend layer quality (AUC of 'rest of day trends')\n", AUC.round(3).to_markdown(index=False)]
    Ys = {}
    for nm, (S, look, terc, u8) in runs.items():
        B, LG = adaptive(S, D, look, terc, u8)
        Y = yearly(B, days, tri, pool); Ys[nm] = Y
        bs = B.assign(year=[d.year for d in B.td]).groupby(["year", "session"]).r.agg(["size", "sum"]).unstack("session").round(1)
        md += [f"\n## {nm}\n", Y.round(2).to_markdown(index=False), "\nBy session (0 ASIA, 1 LONDON, 2 NY: trades / R)\n", bs.to_markdown()]
        B.to_parquet(P / f"uni2_book_{nm.split()[0].replace(':', '')}_{look}{'_8h' if u8 else ''}.parquet")
        log(nm); print(Y.round(2).to_string(index=False), flush=True)
    Yp = Ys["U2-SPLIT+DAY (primary)"].set_index("year"); Ysp = Ys["U2-SPLIT"].set_index("year")
    ver = []
    for y in (2024, 2025, 2026):
        r = Yp.loc[y]; pm, _ = map(int, r["pos months"].split("/"))
        c = {"1 totR>0 & Sharpe>TRIAD": r.totR > 0 and r.Sharpe > r["TRIAD Sharpe"], "2 top10 <= 60%": r["top10 days % of R"] <= 60,
             "3 pos months": pm >= (7 if y == 2026 else 8), "4 win >= 50%": r["win %"] >= 50, "5 longest DD <= 60d": r["longest DD days"] <= 60}
        ver.append({"year": y, **{k: "ok" if v else "FAIL" for k, v in c.items()}, "layer helps (Sharpe > U2-SPLIT)": r.Sharpe > Ysp.loc[y, "Sharpe"]})
    V = pd.DataFrame(ver)
    allok = (V[[c for c in V.columns if c[0].isdigit()]] == "ok").all().all()
    layer = int(V["layer helps (Sharpe > U2-SPLIT)"].sum()) >= 2
    md += ["\n## Registered verdict\n", V.to_markdown(index=False), f"\n**Primary: {'PASS' if allok else 'PARTIAL / FAIL'}**; "
           f"day-trend layer: **{'KEPT' if layer else 'NOT kept'}** (helps in {int(V.iloc[:, -1].sum())}/3 years)\n"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(V.to_string(index=False)); print("PASS" if allok else "PARTIAL / FAIL", "layer", "KEPT" if layer else "NOT kept")


if __name__ == "__main__":
    main()
