"""INTRA-F Phase L (docs/INTRA_F.md): other lenses (NO-TREND features, SHORT 120-min label, both) on the six sources, TOP-7
selection, vs the base TOP-7. One run. Writes reports/intra_f_l.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
LAB = P / "intra_f_l_labels.parquet"
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet")
if not LAB.exists():
    from factory_common import load  # noqa: E402
    from tsr import calendar as cal_mod  # noqa: E402
    from tsr.backtest import simulate  # noqa: E402
    from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
    from tsr.features import next_news_utc  # noqa: E402
    from tsr.levels import day_end_utc  # noqa: E402
    D = load(); bars = D["bars"]; idx = bars.index
    i = R0.i.to_numpy(); s = R0.side.to_numpy()
    cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": 15.0, "force_exit_ts": fe,
                                     "time_stop_bars": 120}), COST)
    assert (t.entry_idx.to_numpy() == R0.entry_idx.to_numpy()).all()
    pd.DataFrame({"i": i, "side": s, "r_T120": t.r.to_numpy()}).to_parquet(LAB); print("T120 labels built", flush=True)
L = pd.read_parquet(LAB)
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
FAM = FAM[FAM.family.isin(SIX)]
R = R0.merge(L, on=["i", "side"])
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
FULL = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
NOTREND = ["hour", "mins", "vol_regime", "m1_vs_h1_atr", "h1_vs_d1_atr", "day_range_rel", "tickvol_rel", "spread_rel", "ahead_1",
           "behind_1", "ahead_2", "behind_2", "rng_15", "rng_60", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2025-04", "2026-11", freq="M")
WINS = {"design 2025-04→12": pd.period_range("2025-04", "2025-12", freq="M"), "2026 (info)": pd.period_range("2026-01", "2026-11", freq="M")}


def rows(f):
    g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
    X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int)
    return X.reset_index(drop=True)


def score(X, feats, ycol):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, feats], X.loc[tr, ycol].clip(-1.2, 4.0)).predict(X.loc[te, feats])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def top7(U, p):
    tdays = U.groupby("m").d.nunique(); sel = np.zeros(len(U), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]; prev = U.m.isin(prevm).to_numpy() & np.isfinite(p)
        if not all(pm in SCORED for pm in prevm) or prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (U.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(7 * nd / prev.sum(), 1.0)))
    B = U[sel].assign(score=p[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def build(feats, ycol):
    parts = []
    for f in SIX:
        X = rows(f); parts.append(X.assign(score=score(X, feats, ycol)))
    A = pd.concat(parts, ignore_index=True)
    U = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    B = top7(U.drop(columns="score"), U.score.to_numpy())
    return B.assign(rr=B[ycol]), A.drop_duplicates(["i", "side"])


LENSES = {"BASE (all features, NONE)": (FULL, "r"), "L1 NO-TREND": (NOTREND, "r"), "L2 SHORT (120 min)": (FULL, "r_T120"),
          "L1+L2": (NOTREND, "r_T120")}
books, pools = {}, {}
for name, (feats, ycol) in LENSES.items():
    books[name], pools[name] = build(feats, ycol); print(name, "built", flush=True)
key_lab = {c: pd.Series(R[c].to_numpy(), index=pd.MultiIndex.from_arrays([R.i, R.side])) for c in ("r", "r_T120")}


def daily(B, ms):
    days = sorted(R[R.m.isin(ms)].d.unique())
    return B[B.m.isin(ms)].groupby("d").rr.sum().reindex(days, fill_value=0.0)


def rdd(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return x.sum() / abs(mdd) if mdd < 0 else np.nan


out = []
for w, ms in WINS.items():
    base_d = daily(books["BASE (all features, NONE)"], ms)
    for name, (feats, ycol) in LENSES.items():
        B = books[name]; g = B[B.m.isin(ms)]; pl = pools[name][pools[name].m.isin(ms)]
        ps_, pp_ = [], []
        for seed in range(20):
            rng = np.random.default_rng(seed); flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            ps_.append(np.nanmean(key_lab[ycol].reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
            pick = []
            for M, gm in g.groupby("m"):
                pm = np.flatnonzero((pl.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
            pp_.append(pl[ycol].to_numpy()[pick].mean())
        d = daily(B, ms); mon = g.groupby("m").rr.sum(); tot = g.rr.sum(); n = len(g)
        res = {"window": w, "book": name, "picks/day": n / len(d), "R": g.rr.mean(), "t": g.rr.mean() / (g.rr.std() / np.sqrt(n)),
               "totR": tot, "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95),
               "skill": g.rr.mean() - np.median(ps_), "max month share": mon.max() / tot if tot > 0 else np.nan,
               "corr with BASE": d.corr(base_d), "ret/DD alone": rdd(d), "ret/DD BASE+lens": rdd(base_d + d), "ret/DD BASE": rdd(base_d)}
        if not name.startswith("BASE"):
            res["PASS"] = bool(res["R"] > 0 and res["t"] >= 2 and res["R"] > res["P-SIDE q95"] and res["R"] > res["P-PICK q95"]
                               and res["max month share"] <= 0.5 and res["corr with BASE"] <= 0.30 and res["ret/DD BASE+lens"] > res["ret/DD BASE"])
        out.append(res)
T = pd.DataFrame(out)
md = ["# INTRA-F Phase L — other lenses on the six sources (TOP-7 selection, $15 stop)\n",
      "Pre-registration: docs/INTRA_F.md (Phase L). One run. PASS is judged on the design window; 2026 = information only.\n",
      T.round(3).to_markdown(index=False)]
(config.REPORTS / "intra_f_l.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
