"""UNI (docs/UNI.md): INTRA-5 + INTRA-F-6 as one book with two templates (T1 = 1 H1-ATR stop TP2, T2 = $15 no target),
12 (family, template) C+D models, one trade per minute, K picks/day. One run. Writes reports/uni.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
LAB1 = P / "uni_t1_labels.parquet"
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet")
R0["A"] = 15.0 / R0.stop_atr
L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
assert (L2.i.to_numpy() == R0.i.to_numpy()).all() and (L2.side.to_numpy() == R0.side.to_numpy()).all()
D = load(); bars = D["bars"]; BIDX = bars.index
if not LAB1.exists():
    from tsr import calendar as cal_mod  # noqa: E402
    from tsr.backtest import simulate  # noqa: E402
    from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
    from tsr.features import next_news_utc  # noqa: E402
    from tsr.levels import day_end_utc  # noqa: E402
    i = R0.i.to_numpy(); s = R0.side.to_numpy(); cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, BIDX[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, pd.DataFrame({"ts": BIDX[i], "side": s, "entry_type": "market", "sl_dist": R0.A.to_numpy(), "tp_r": 2.0,
                                     "force_exit_ts": fe}), COST)
    pd.DataFrame({"i": i, "side": s, "r_T1": t.r.to_numpy(), "x_T1": t.exit_idx.to_numpy()}).to_parquet(LAB1)
    print("T1 labels built", flush=True)
L1 = pd.read_parquet(LAB1)
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
FAM = FAM[FAM.family.isin(SIX)]
R0["m"] = R0.entry_time.dt.tz_convert(None).dt.to_period("M"); R0["d"] = R0.entry_time.dt.tz_convert("America/New_York").dt.date
FEATS = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2025-04", "2026-11", freq="M")
END = pd.Timestamp("2026-11-05").date()
H = {"H1 2025-04→12": (pd.Timestamp("2025-04-01").date(), pd.Timestamp("2025-12-31").date()),
     "H2 2026-01→11-05": (pd.Timestamp("2026-01-01").date(), END)}


def tmpl_rows(t):
    R = R0.copy()
    if t == "T1":
        st = R.A.to_numpy(); R["r"] = L1.r_T1.to_numpy(); R["exit_idx"] = L1.x_T1.to_numpy()
        keep = ~L2.news_block.to_numpy()
    else:
        st = np.full(len(R), 15.0); R["r"] = L2.r_F15.to_numpy(); R["exit_idx"] = L2.x_F15.to_numpy()
        keep = (15.0 / R.A >= 0.6).to_numpy() & ~L2.news_block.to_numpy()
    R["stop"] = st; R["stop_atr"] = st / R.A; R["noise"] = R0.noise * 15.0 / st; R["inv"] = R0.inv * 15.0 / st
    keep &= np.isfinite(R.r.to_numpy())
    R = R[keep].reset_index(drop=True)
    R["exit_time"] = BIDX[np.clip(R.exit_idx.to_numpy().astype(np.int64), 0, len(BIDX) - 1)]
    return R.assign(tmpl=t)


def score(X):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, FEATS], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, FEATS])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


POOL = {}
for t in ("T1", "T2"):
    R = tmpl_rows(t); parts = []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        parts.append(X.assign(score=score(X), fam=f)); print(t, f, "scored", flush=True)
    A = pd.concat(parts, ignore_index=True)
    POOL[t] = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
U = pd.concat(POOL.values(), ignore_index=True)
U = U[np.isfinite(U.score)].reset_index(drop=True)
U.to_parquet(P / "uni_pool.parquet")
opp = {t: pd.Series(POOL[t].r.to_numpy(), index=pd.MultiIndex.from_arrays([POOL[t].i, POOL[t].side])) for t in POOL}
oppL = {"T1": pd.Series(L1.r_T1.to_numpy(), index=pd.MultiIndex.from_arrays([L1.i, L1.side])),
        "T2": pd.Series(L2.r_F15.to_numpy(), index=pd.MultiIndex.from_arrays([L2.i, L2.side]))}


def select(U, K):
    tdays = R0.groupby("m").d.nunique(); p = U.score.to_numpy(); sel = np.zeros(len(U), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]; prev = U.m.isin(prevm).to_numpy()
        if not all(pm in SCORED for pm in prevm) or prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (U.m == M).to_numpy() & (p >= np.quantile(p[prev], 1 - min(K * nd / prev.sum(), 1.0)))
    return U[sel].sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx").reset_index(drop=True)


rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) if pd.Timestamp("2025-04-01").date() <= d <= END)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet"); IF = pd.read_parquet(P / "intra_f_stop_books.parquet"); IF = IF[IF.variant == "F15"]
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
BASE2 = (0.5 * I5.groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0) + 0.25 * IF.groupby("d").r.sum().reindex(DATES, fill_value=0.0))


def stats(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"totR": x.sum(), "Sharpe": x.mean() / x.std() * np.sqrt(252), "maxDD": mdd, "ret/DD": x.sum() / abs(mdd), "worst day": x.min()}


inH = lambda x, a, b: x[[(a <= d <= b) for d in x.index]]  # noqa: E731
out, extra, books = [], [], {}
for nm, x in (("BASE2 (I5×0.5 + IF×0.25)", BASE2),):
    for hn, (a, b) in H.items():
        out.append({"book": nm, "window": hn, **stats(inH(x, a, b))})
for K in (12, 8, 16):
    B = select(U, K); books[K] = B
    d = B.groupby("d").r.sum().reindex(DATES, fill_value=0.0)
    k = BASE2.std() / d.std(); ds = d * k
    for hn, (a, b) in H.items():
        g = B[(B.d >= a) & (B.d <= b)]
        ps = []
        alt = np.full(len(g), np.nan)
        for t in ("T1", "T2"):
            mk = (g.tmpl == t).to_numpy()
            alt[mk] = oppL[t].reindex(list(zip(g.i.to_numpy()[mk], -g.side.to_numpy()[mk]))).to_numpy()
        for sd in range(20):
            flip = np.random.default_rng(sd).random(len(g)) < .5
            ps.append(np.nanmean(np.where(flip, alt, g.r.to_numpy())))
        st = stats(inH(ds, a, b))
        out.append({"book": f"UNI-{K}", "window": hn, "trades/day": len(g) / len(inH(ds, a, b)), "R": g.r.mean(),
                    "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))), "skill": g.r.mean() - np.median(ps),
                    "T1 share": (g.tmpl == "T1").mean(), **st,
                    "corr BASE2": inH(d, a, b).corr(inH(BASE2, a, b)),
                    "3-book Sharpe (+v1.2)": stats(inH(ds + V12, a, b))["Sharpe"],
                    "3-book ret/DD (+v1.2)": stats(inH(ds + V12, a, b))["ret/DD"]})
    if K == 12:
        for hn, (a, b) in H.items():
            out.append({"book": "BASE3 (+v1.2)", "window": hn, **{k_: v for k_, v in stats(inH(BASE2 + V12, a, b)).items()}})
T = pd.DataFrame(out)
B12 = books[12].copy()
B12["band"] = pd.cut(B12.A, [0, 10, 15, 20, 1e9], labels=["<$10", "$10–15", "$15–20", ">$20"])
band = B12.groupby(["band", "tmpl"], observed=False).r.agg(["size", "mean"]).unstack("tmpl").round(3)
base = T[T.book.str.startswith("BASE2")].set_index("window"); u = T[T.book == "UNI-12"].set_index("window")
PASS = all(u.loc[h, "Sharpe"] > base.loc[h, "Sharpe"] and u.loc[h, "ret/DD"] > base.loc[h, "ret/DD"] for h in H)
books[12].to_parquet(P / "uni12_book.parquet")
md = ["# UNI — INTRA-5 + INTRA-F-6 as one book with two templates\n",
      "Pre-registration: docs/UNI.md. One run. UNI daily R scaled to BASE2's daily std (Sharpe and ret/DD are scale-free).\n",
      T.round(3).to_markdown(index=False), "\n## UNI-12: trades and R by H1 ATR band and template\n", band.to_markdown(),
      f"\n**VERDICT: {'PASS — UNI-12 beats the two books' if PASS else 'FAIL — the two separate books stay'}**"]
(config.REPORTS / "uni.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
