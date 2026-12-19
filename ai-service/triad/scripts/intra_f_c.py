"""INTRA-F Phase C (docs/INTRA_F.md): exit heads (NONE / TP2 / TP3 / TIME120) per family vs the SEPARATE-NONE baseline.
No position cap. One run. Writes reports/intra_f_c.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
EXITS = ["NONE", "TP2", "TP3", "TIME120"]
LAB = P / "intra_f_c_labels.parquet"
R = pd.read_parquet(P / "intra_f_a2_rows.parquet")
if not LAB.exists():
    from factory_common import load  # noqa: E402
    from tsr import calendar as cal_mod  # noqa: E402
    from tsr.backtest import simulate  # noqa: E402
    from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
    from tsr.features import next_news_utc  # noqa: E402
    from tsr.levels import day_end_utc  # noqa: E402
    D = load(); bars = D["bars"]; idx = bars.index
    i = R.i.to_numpy(); s = R.side.to_numpy()
    cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    L = pd.DataFrame({"i": i, "side": s, "r_NONE": R.r.to_numpy()})
    for ex, kw in (("TP2", {"tp_r": 2.0}), ("TP3", {"tp_r": 3.0}), ("TIME120", {"time_stop_bars": 120})):
        t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": 15.0, "force_exit_ts": fe, **kw}), COST)
        assert (t.entry_idx.to_numpy() == R.entry_idx.to_numpy()).all()
        L[f"r_{ex}"] = t.r.to_numpy(); L[f"x_{ex}"] = t.exit_idx.to_numpy()
    L["x_NONE"] = R.exit_idx.to_numpy()
    L.to_parquet(LAB); print("labels built", flush=True)
L = pd.read_parquet(LAB)
R = R.merge(L.drop(columns=["r_NONE"]), on=["i", "side"])
R["r_NONE"] = R.r
FAM = pd.read_parquet(P / "intra_f_a2_fam.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
FIVE = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK"]
BASE = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2025-12", freq="M")
WIN = {"MAIN": pd.period_range("2025-07", "2025-12", freq="M"), "ROBUST": pd.period_range("2025-04", "2025-06", freq="M")}
TRADED = pd.period_range("2025-04", "2025-12", freq="M")
lab_by = {ex: pd.Series(R[f"r_{ex}"].to_numpy(), index=pd.MultiIndex.from_arrays([R.i, R.side])) for ex in EXITS}


def rows(f):
    g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
    X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int)
    return X.reset_index(drop=True)


def score(X, ycol):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            xcol = "x_" + ycol[2:]
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy()   # NONE exit is the latest exit → safe for all heads
            te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, BASE], X.loc[tr, ycol].clip(-1.2, 4.0)).predict(X.loc[te, BASE])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def select(X, p, per_day=5):
    tdays = X.groupby("m").d.nunique(); sel = np.zeros(len(X), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]
        prev = X.m.isin(prevm).to_numpy() & np.isfinite(p)
        if not all(pm in SCORED for pm in prevm) or prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (X.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
    return sel


base_parts, multi_parts, pools = [], [], []
for f in FIVE:
    X = rows(f)
    preds = {ex: score(X, f"r_{ex}") for ex in EXITS}
    pN = preds["NONE"]
    sN = select(X, pN)
    base_parts.append(X[sN].assign(score=pN[sN], exit="NONE", rr=X.r_NONE[sN]))
    Pm = np.vstack([preds[ex] for ex in EXITS])
    best = np.nanargmax(np.where(np.isfinite(Pm), Pm, -9), axis=0); pmax = np.nanmax(Pm, axis=0)
    sM = select(X, pmax)
    ch = np.array(EXITS)[best]
    rr = np.choose(best, [X[f"r_{ex}"].to_numpy() for ex in EXITS])
    xx = np.choose(best, [X[f"x_{ex}"].to_numpy() for ex in EXITS])
    multi_parts.append(X[sM].assign(score=pmax[sM], exit=ch[sM], rr=rr[sM], exit_idx=xx[sM]))
    pools.append(X)
    print(f, "done", flush=True)
POOL = pd.concat(pools).drop_duplicates(["i", "side"])


def one_side(B):
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def evaluate(name, B):
    out = []
    for wn, months in WIN.items():
        g = B[B.m.isin(months)]; pl = POOL[POOL.m.isin(months)]
        days = sorted(R[R.m.isin(months)].d.unique())
        ps_, pp_ = [], []
        for seed in range(20):
            rng = np.random.default_rng(seed)
            flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            vals = [lab_by[ex].get((a, b_), np.nan) for a, b_, ex in zip(g.i.to_numpy(), sides, g.exit.to_numpy())]
            ps_.append(np.nanmean(vals))
            pick = []
            for M, gm in g.groupby("m"):
                pm = np.flatnonzero((pl.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
            pp_.append(pl.r_NONE.to_numpy()[pick].mean())
        day = g.groupby("d").rr.sum().reindex(days, fill_value=0.0); eq = day.cumsum()
        mon = g.groupby("m").rr.agg(["mean", "sum"]); tot = g.rr.sum(); n = len(g)
        out.append({"book": name, "window": wn, "picks/day": n / len(days), "R": g.rr.mean(), "t": g.rr.mean() / (g.rr.std() / np.sqrt(n)),
                    "totR": tot, "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95),
                    "skill": g.rr.mean() - np.median(ps_), "max month share": mon["sum"].max() / tot if tot > 0 else np.nan,
                    "worst month R": mon["mean"].min(), "worst day R": day.min(), "maxDD R": (eq - eq.cummax()).min()})
    return out


BASEB = one_side(pd.concat(base_parts, ignore_index=True)); MULTI = one_side(pd.concat(multi_parts, ignore_index=True))
T = pd.DataFrame(evaluate("SEPARATE-NONE (baseline)", BASEB) + evaluate("C-MULTI", MULTI))
mix = MULTI[MULTI.m.isin(WIN["MAIN"])].exit.value_counts(normalize=True).round(2).to_dict()
byexit = MULTI[MULTI.m.isin(WIN["MAIN"])].groupby("exit").rr.agg(["size", "mean"]).round(3)
b = T[T.book.str.startswith("SEP")].set_index("window"); c = T[T.book == "C-MULTI"].set_index("window")
ok = (c.loc["MAIN", "totR"] >= b.loc["MAIN", "totR"]) and (c.loc["MAIN", "R"] >= b.loc["MAIN", "R"]) and c.loc["MAIN", "skill"] >= 0.05 \
    and c.loc["MAIN", "max month share"] <= 0.5 and c.loc["ROBUST", "R"] > 0 and c.loc["MAIN", "maxDD R"] >= 1.1 * b.loc["MAIN", "maxDD R"]
verdict = "C-MULTI REPLACES exit NONE" if ok else "exit NONE STAYS"
md = ["# INTRA-F Phase C — exit heads (no cap, $15 stop)\n", "Pre-registration: docs/INTRA_F.md (Phase C). One run.\n",
      T.round(3).to_markdown(index=False), f"\nC-MULTI exit mix (MAIN): {mix}\n", byexit.to_markdown(), f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "intra_f_c.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
