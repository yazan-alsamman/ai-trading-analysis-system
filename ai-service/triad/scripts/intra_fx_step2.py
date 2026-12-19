"""INTRA-F-X step 2 (docs/INTRA_FX.md, Amendment 1): the 5 reversion families in the INTRA-F machine, 2024-01 → 2025-12 only.
Writes reports/intra_fx_step2.md (+ data/processed/intra_fx_step2_rows.parquet)."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
FAMS = ["LAB:EMAX_R", "LAB:RSI2", "S:S2", "S:S8", "LAB:EXTREME"]
FEATS = intraf.FEAT
SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M")
CHOOSE = (pd.Timestamp("2024-07-01", tz="UTC"), pd.Timestamp("2025-04-01", tz="UTC"))

D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars); cal = cal_mod.load_all()
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
S = S[S.family.isin(FAMS) & (S.time_utc >= "2024-01-01") & (S.time_utc < "2026-01-01")].copy()
S["i"] = idx.searchsorted(S.time_utc.dt.as_unit("ns").to_numpy(), side="left") - 1
S = S[(S.i > 300) & (S.i < len(idx) - 2)].sort_values(["family", "i"]).drop_duplicates(["family", "i"])
S["trig"] = S.dir.astype(int)
S["struct"] = (S.entry - S.stop).abs(); S["tpdist"] = (S.tp - S.entry).abs()
F = S[["i", "trig", "family"]].reset_index(drop=True)
R = intraf.rows(bars, b, F, cal)                                    # unique minutes × both sides, features with $15
m5, atr5 = intraf._m5(bars)
k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8, (idx[R.i.to_numpy()] + pd.Timedelta(minutes=1)).asi8, side="right") - 1
R["atr5"] = atr5.to_numpy()[k5]; R["A"] = 15.0 / R.stop_atr
rows = []
for fam in FAMS:
    g = S[S.family == fam][["i", "trig", "struct", "tpdist"]]
    X = R.merge(g, on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X["family"] = fam
    rows.append(X)
X = pd.concat(rows, ignore_index=True)
STOPS = {"S-FIX": lambda X: np.full(len(X), 15.0), "S-ATR": lambda X: X.A.to_numpy(),
         "S-STRUCT": lambda X: np.clip(X.struct.to_numpy() + 0.1 * X.atr5.to_numpy(), 6.0, 20.0)}
for nm, fn in STOPS.items():
    st = fn(X); tp_r = X.tpdist.to_numpy() / st
    t = simulate(bars, pd.DataFrame({"ts": idx[X.i.to_numpy()], "side": X.side.to_numpy(), "entry_type": "market", "sl_dist": st,
                                     "tp_r": np.where(np.isfinite(tp_r) & (tp_r > 0), tp_r, np.nan), "force_exit_ts": X.force_exit}), COST)
    X[f"r_{nm}"] = t.r.to_numpy(); X[f"x_{nm}"] = t.exit_idx.to_numpy(); X[f"st_{nm}"] = st
    X[f"ok_{nm}"] = t.filled.to_numpy() & (st / X.A.to_numpy() >= 0.6) & ~X.news_block.to_numpy()
    print(nm, "labels", flush=True)
X["entry_time"] = idx[np.minimum(X.i.to_numpy() + 1, len(idx) - 1)]
X["m"] = X.entry_time.dt.tz_convert(None).dt.to_period("M")
X["d"] = X.entry_time.dt.tz_convert("America/New_York").dt.date
X.to_parquet(P / "intra_fx_step2_rows.parquet")

# stop choice per family on 2024-07 → 2025-03 (trigger side, RAW)
choice, ctab = {}, []
for fam in FAMS:
    g = X[(X.family == fam) & (X.with_trigger == 1) & (X.entry_time >= CHOOSE[0]) & (X.entry_time < CHOOSE[1])]
    res = {nm: g.loc[g[f"ok_{nm}"], f"r_{nm}"].mean() for nm in STOPS}
    ns_ = {nm: int(g[f"ok_{nm}"].sum()) for nm in STOPS}
    choice[fam] = max(res, key=lambda k: -np.inf if not np.isfinite(res[k]) else res[k])
    ctab.append({"family": fam, **{f"RAW R {k}": v for k, v in res.items()}, **{f"n {k}": v for k, v in ns_.items()}, "chosen": choice[fam]})
CT = pd.DataFrame(ctab)


def score(G):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(G), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((G.m >= M - 12) & (G.m < M) & (G.exit_time < ms)).to_numpy(); te = (G.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(G.loc[tr, FEATS], G.r[tr].clip(-1.2, 4.0)).predict(G.loc[te, FEATS])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def select(G, p, per_day=5):
    tdays = G.groupby("m").d.nunique(); sel = np.zeros(len(G), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]; prev = G.m.isin(prevm).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (G.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
    B = G[sel].assign(score=p[sel])
    return B.sort_values(["i", "score"], ascending=[True, False]).drop_duplicates("i")


IFB = pd.read_parquet(P / "intra_f_stop_books.parquet"); IFB = IFB[IFB.variant == "F15"]
ifd = IFB.groupby("d").r.sum()
lose_days = set(ifd[(ifd < 0)].index)
out = []
for fam in FAMS:
    nm = choice[fam]
    G = X[(X.family == fam) & X[f"ok_{nm}"]].copy()
    G["r"] = G[f"r_{nm}"]; G["exit_time"] = idx[np.clip(G[f"x_{nm}"].to_numpy().astype(np.int64), 0, len(idx) - 1)]
    G = G.reset_index(drop=True)
    ntrain = int(((G.m >= pd.Period("2024-01", "M")) & (G.m < pd.Period("2025-01", "M"))).sum())
    p = score(G)
    if not np.isfinite(p).any():
        out.append({"family": fam, "stop": nm, "train rows 2024": ntrain, "note": "too few rows to train (< 2,000)"}); continue
    B = select(G, p); g = B[B.m.isin(TRADED)]
    pool = G[G.m.isin(TRADED)]
    lab = pd.Series(G.r.to_numpy(), index=pd.MultiIndex.from_arrays([G.i, G.side]))
    ps_, pp_ = [], []
    for sd in range(20):
        rng = np.random.default_rng(sd); flip = rng.random(len(g)) < .5
        ps_.append(np.nanmean(lab.reindex(list(zip(g.i, np.where(flip, -g.side, g.side)))).to_numpy()))
        pick = []
        for M, gm in g.groupby("m"):
            pm = np.flatnonzero((pool.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
        pp_.append(pool.r.to_numpy()[pick].mean())
    mon = g.groupby("m").r.sum(); tot = g.r.sum(); n = len(g)
    ld = g[g.d.isin(lose_days)]
    res = {"family": fam, "stop": nm, "train rows 2024": ntrain, "picks": n, "picks/day": n / max(pool.d.nunique(), 1),
           "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(n)) if n > 2 else np.nan, "totR": tot,
           "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95), "skill": g.r.mean() - np.median(ps_),
           "max month share": mon.max() / tot if tot > 0 else np.nan, "R on INTRA-F losing days": ld.r.mean(), "n on losing days": len(ld),
           "with-trigger share": g.with_trigger.mean()}
    res["USEFUL"] = bool(res["R"] > res["P-SIDE q95"] and res["R"] > res["P-PICK q95"] and res["t"] >= 2
                         and res["max month share"] <= 0.5 and res["skill"] >= 0.05 and res["R on INTRA-F losing days"] > 0)
    out.append(res)
T = pd.DataFrame(out)
md = ["# INTRA-F-X step 2 — the 5 reversion families in the INTRA-F machine (design 2025-04 → 12)\n",
      "Pre-registration: docs/INTRA_FX.md (Amendment 1). One run. 2026 not built.\n",
      "## Stop choice (2024-07 → 2025-03, trigger side, RAW)\n", CT.round(3).to_markdown(index=False),
      "\n## Tournament\n", T.round(3).to_markdown(index=False),
      f"\n**USEFUL: {', '.join(T[T.get('USEFUL', False) == True].family) if 'USEFUL' in T else 'none'}**"]  # noqa: E712
(config.REPORTS / "intra_fx_step2.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
