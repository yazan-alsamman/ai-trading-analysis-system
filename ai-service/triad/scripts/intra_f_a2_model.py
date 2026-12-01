"""INTRA-F Phase A2 model (docs/INTRA_F.md): the C+D machine per candidate family, TEST 2025-07 → 2025-12. One run.
Writes reports/intra_f_a2.md."""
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
FAMS = ["PULLBACK", "LEVEL", "TIMEGRID", "DAYEXT", "SESSION", "COMPRESS", "IMPULSE", "NEAR-INV"]
flags = pd.crosstab(FAM.i, FAM.family).reindex(columns=FAMS, fill_value=0).clip(upper=1)
BASE = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
TEST = pd.period_range("2025-07", "2025-12", freq="M")
SCORED = pd.period_range("2025-04", "2025-12", freq="M")
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]


def family_rows(name):
    if name == "POOLED":
        f = FAM.drop_duplicates("i", keep="first")       # with_trigger from the first family listed for that minute
        X = R.merge(f[["i", "trig"]], on="i")
        X = X.merge(flags, left_on="i", right_index=True)
        feats = BASE + FAMS
    else:
        f = FAM[FAM.family == name].drop_duplicates("i", keep="first")
        X = R.merge(f[["i", "trig"]], on="i"); feats = BASE
    X["with_trigger"] = (X.side == X.trig).astype(int)
    return X.reset_index(drop=True), feats


def run(name):
    X, feats = family_rows(name)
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
    p = np.nanmean(np.vstack(ps), axis=0)
    tdays = X.groupby("m").d.nunique()
    sel = np.zeros(len(X), bool)
    for M in TEST:
        prev = X.m.isin([M - 3, M - 2, M - 1]).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        nd = int(tdays.reindex([M - 3, M - 2, M - 1]).fillna(0).sum())
        thr = np.quantile(p[prev], 1 - min(5 * nd / prev.sum(), 1.0))
        sel |= (X.m == M).to_numpy() & np.isfinite(p) & (p >= thr)
    B = X[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    # placebos
    key = X.set_index(["i", "side"]).index
    pos = pd.Series(np.arange(len(X)), index=key)
    ps_, pp_ = [], []
    for seed in range(20):
        rng = np.random.default_rng(seed)
        flip = rng.random(len(B)) < .5
        sides = np.where(flip, -B.side.to_numpy(), B.side.to_numpy())
        j = pos.reindex(list(zip(B.i.to_numpy(), sides))).to_numpy()
        ps_.append(X.r.to_numpy()[j[np.isfinite(j)].astype(int)].mean())
        pick = []
        for M, g in B.groupby("m"):
            pool = np.flatnonzero((X.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
        pp_.append(X.r.to_numpy()[pick].mean())
    mon = B.groupby("m").r.agg(["size", "mean", "sum"])
    tot = B.r.sum()
    days = sorted(X[X.m.isin(TEST)].d.unique())
    day = B.groupby("d").r.sum().reindex(days, fill_value=0.0)
    n = len(B)
    res = {"family": name, "candidates/day": X[X.m.isin(TEST)].i.nunique() / len(days), "picks": n, "picks/day": n / len(days),
           "R": B.r.mean(), "t": B.r.mean() / (B.r.std() / np.sqrt(n)) if n > 2 else np.nan,
           "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95), "P-SIDE med": np.median(ps_),
           "max month share": mon["sum"].max() / tot if tot > 0 else np.nan, "worst month R": mon["mean"].min(),
           "corr INTRA-5": day.corr(I5.reindex(days, fill_value=0.0)), "with-trigger share": B.with_trigger.mean()}
    print(name, {k: round(v, 3) if isinstance(v, float) else v for k, v in res.items()}, flush=True)
    return res, mon["mean"].rename(name)


out, mons = [], []
for name in FAMS + ["POOLED"]:
    r, m = run(name); out.append(r); mons.append(m)
T = pd.DataFrame(out)
T["USEFUL"] = (T.R > T["P-SIDE q95"]) & (T.R > T["P-PICK q95"]) & (T.t >= 2) & (T["max month share"] <= 0.5)
best_trig = T.set_index("family").loc[["PULLBACK", "LEVEL"], "R"].max()
tg = T.set_index("family").loc["TIMEGRID", "R"]
moments = "MOMENTS DON'T MATTER (TIMEGRID ≥ best trigger − 0.02)" if tg >= best_trig - 0.02 else "MOMENTS MATTER (TIMEGRID below the trigger families)"
useful = T[T.USEFUL].family.tolist()
verdict = f"USEFUL: {', '.join(useful)}" if useful else "NO USEFUL FAMILY → STOP INTRA-F"
md = ["# INTRA-F Phase A2 — candidate-source tournament (TEST 2025-07 → 2025-12, $15 stop, no target)\n",
      "Pre-registration: docs/INTRA_F.md (Phase A2). One run.\n", T.round(3).to_markdown(index=False),
      "\n## Mean R by month (TEST)\n", pd.concat(mons, axis=1).round(3).to_markdown(),
      f"\n**{moments}** (TIMEGRID {tg:+.3f} vs best trigger {best_trig:+.3f})", f"\n# Verdict: **{verdict}**"]
(config.REPORTS / "intra_f_a2.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
