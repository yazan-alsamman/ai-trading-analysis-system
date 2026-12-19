"""INTRA-F Phase B (docs/INTRA_F.md): SEPARATE vs JOINT-10 / JOINT-25 books on the five useful families. One run.
Writes reports/intra_f_b.md."""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra_f_a2_rows.parquet")
FAM = pd.read_parquet(P / "intra_f_a2_fam.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
FIVE = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK"]
FAM = FAM[FAM.family.isin(FIVE)]
BASE = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2025-12", freq="M")
WIN = {"MAIN": pd.period_range("2025-07", "2025-12", freq="M"), "ROBUST": pd.period_range("2025-04", "2025-06", freq="M")}
TRADED = pd.period_range("2025-04", "2025-12", freq="M")
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
r_by = pd.Series(R.r.to_numpy(), index=pd.MultiIndex.from_arrays([R.i, R.side]))


def rows(fams, flags=False):
    f = FAM[FAM.family.isin(fams)].drop_duplicates("i", keep="first")
    X = R.merge(f[["i", "trig"]], on="i")
    X["with_trigger"] = (X.side == X.trig).astype(int)
    feats = list(BASE)
    if flags:
        fl = pd.crosstab(FAM.i, FAM.family).reindex(columns=FIVE, fill_value=0).clip(upper=1)
        X = X.merge(fl, left_on="i", right_index=True); feats += FIVE
    return X.reset_index(drop=True), feats


def score(X, feats):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, feats], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, feats])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def select(X, p, per_day):
    tdays = X.groupby("m").d.nunique(); sel = np.zeros(len(X), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]
        if not all(pm in SCORED for pm in prevm):
            continue
        prev = X.m.isin(prevm).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (X.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
    return X[sel].assign(score=p[sel])


def one_side(B):
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def max_open(B):
    ev = np.r_[B.entry_idx.to_numpy(), B.exit_idx.to_numpy() + 0.5]
    w = np.r_[np.ones(len(B)), -np.ones(len(B))]
    return int(np.cumsum(w[np.argsort(ev, kind="stable")]).max()) if len(B) else 0


def evaluate(name, B, pool):
    out = []
    for wn, months in WIN.items():
        g = B[B.m.isin(months)]; pl = pool[pool.m.isin(months)]
        days = sorted(R[R.m.isin(months)].d.unique()); nd = len(days)
        ps_, pp_ = [], []
        for seed in range(20):
            rng = np.random.default_rng(seed)
            flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            ps_.append(np.nanmean(r_by.reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
            pick = []
            for M, gm in g.groupby("m"):
                pool_m = np.flatnonzero((pl.m == M).to_numpy())
                pick += list(rng.choice(pool_m, size=min(len(gm), len(pool_m)), replace=False))
            pp_.append(pl.r.to_numpy()[pick].mean())
        day = g.groupby("d").r.sum().reindex(days, fill_value=0.0); eq = day.cumsum()
        mon = g.groupby("m").r.agg(["mean", "sum"]); tot = g.r.sum()
        n = len(g)
        out.append({"method": name, "window": wn, "picks/day": n / nd, "R": g.r.mean(),
                    "t": g.r.mean() / (g.r.std() / np.sqrt(n)) if n > 2 else np.nan, "totR": tot,
                    "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95),
                    "skill (R − P-SIDE med)": g.r.mean() - np.median(ps_),
                    "max month share": mon["sum"].max() / tot if tot > 0 else np.nan, "worst month R": mon["mean"].min(),
                    "corr INTRA-5": day.corr(I5.reindex(days, fill_value=0.0)), "max open": max_open(g),
                    "worst day R": day.min(), "maxDD R": (eq - eq.cummax()).min()})
    return out, B.groupby("m").r.mean().rename(name)


rows_out, mons = [], []
# SEPARATE
parts, pools = [], []
for f in FIVE:
    X, feats = rows([f]); p = score(X, feats)
    parts.append(select(X, p, 5).assign(fam=f)); pools.append(X)
    print(f, "scored", flush=True)
SEP = one_side(pd.concat(parts, ignore_index=True))
POOL5, feats5 = rows(FIVE, flags=True)
o, m = evaluate("SEPARATE", SEP, POOL5); rows_out += o; mons.append(m)
fam_mix = SEP[SEP.m.isin(WIN["MAIN"])].fam.value_counts(normalize=True).round(2).to_dict()
# JOINT
pJ = score(POOL5, feats5); print("JOINT scored", flush=True)
for k in (10, 25):
    BJ = one_side(select(POOL5, pJ, k))
    o, m = evaluate(f"JOINT-{k}", BJ, POOL5); rows_out += o; mons.append(m)
T = pd.DataFrame(rows_out)
passed = []
for meth, g in T.groupby("method", sort=False):
    a = g.set_index("window")
    mn, rb = a.loc["MAIN"], a.loc["ROBUST"]
    ok = (mn.R > mn["P-SIDE q95"]) and (mn.R > mn["P-PICK q95"]) and mn.t >= 2 and mn["max month share"] <= 0.5 \
        and mn["skill (R − P-SIDE med)"] >= 0.05 and rb.R > 0
    passed.append({"method": meth, "PASS": ok, "MAIN totR": mn.totR})
G = pd.DataFrame(passed)
win = G[G.PASS].sort_values("MAIN totR", ascending=False)
verdict = f"→ Phase C with {win.iloc[0].method}" if len(win) else "none passed → Phase C with DAYEXT and LEVEL as separate books"
md = ["# INTRA-F Phase B — combining the five useful sources ($15 stop, no target)\n", "Pre-registration: docs/INTRA_F.md (Phase B). One run.\n",
      T.round(3).to_markdown(index=False), "\n## Pass\n", G.to_markdown(index=False),
      f"\nSEPARATE family mix (MAIN): {fam_mix}", "\n## Mean R by month\n", pd.concat(mons, axis=1).round(3).to_markdown(),
      f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "intra_f_b.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
