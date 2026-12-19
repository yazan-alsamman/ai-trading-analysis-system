"""INTRA-F Phase STOP (docs/INTRA_F.md): adaptive stop capped at $20 vs fixed $15, on the TOP-7-6 book, with the Phase F skip
(stop / H1 ATR < 0.6) and the news fix. One run. Writes reports/intra_f_stop.md (+ data/processed/intra_f_stop_labels.parquet,
intra_f_stop_books.parquet)."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
LAB = P / "intra_f_stop_labels.parquet"
VARS = {"F15": ("fix", 15.0), "F20": ("fix", 20.0), "A0.6": ("atr", 0.6), "A0.8": ("atr", 0.8), "A1.0": ("atr", 1.0)}
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet")
R0["A"] = 15.0 / R0.stop_atr


def stop_of(v):
    kind, k = VARS[v]
    return np.full(len(R0), k) if kind == "fix" else np.clip(k * R0.A.to_numpy(), 6.0, 20.0)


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
    news_block = np.asarray(nxt.notna() & (nxt <= idx[i] + pd.Timedelta(minutes=1)))   # news fix: release ≤ 5 min away
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"i": i, "side": s, "news_block": news_block})
    for v in VARS:
        t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": stop_of(v),
                                         "force_exit_ts": fe}), COST)
        out[f"r_{v}"] = t.r.to_numpy(); out[f"x_{v}"] = t.exit_idx.to_numpy()
        print(v, "labels", flush=True)
    out.to_parquet(LAB)
L = pd.read_parquet(LAB)
from factory_common import load as _load  # noqa: E402
BIDX = _load()["bars"].index
assert (BIDX[R0.exit_idx.to_numpy().astype(np.int64)] == R0.exit_time).all()
assert (L.i.to_numpy() == R0.i.to_numpy()).all() and (L.side.to_numpy() == R0.side.to_numpy()).all()
N = len(pd.read_parquet(P / "intra5_daily_R.parquet"))  # noqa: F841 (sanity load)
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
FAM = FAM[FAM.family.isin(SIX)]
R0["m"] = R0.entry_time.dt.tz_convert(None).dt.to_period("M"); R0["d"] = R0.entry_time.dt.tz_convert("America/New_York").dt.date
FEATS = intra5.CTX + ["side", "with_trigger", "stop_atr", "noise", "inv", "mins_open"]
SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2025-04", "2026-11", freq="M")
WINS = {"2025-04→12": pd.period_range("2025-04", "2025-12", freq="M"), "2026": pd.period_range("2026-01", "2026-11", freq="M")}
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
dates = sorted(R0[R0.m.isin(TRADED)].d.unique())
V12_END = pd.Timestamp("2026-11-05").date()


def variant_rows(v):
    st = stop_of(v)
    R = R0.copy()
    R["stop"] = st; R["r"] = L[f"r_{v}"].to_numpy(); R["exit_idx"] = L[f"x_{v}"].to_numpy()
    xi = R.exit_idx.to_numpy()
    R["exit_time"] = BIDX[np.clip(np.nan_to_num(xi, nan=0).astype(np.int64), 0, len(BIDX) - 1)]
    R["stop_atr"] = st / R.A; R["noise"] = R0.noise * 15.0 / st; R["inv"] = R0.inv * 15.0 / st
    keep = (R.stop_atr >= 0.6).to_numpy() & ~L.news_block.to_numpy() & np.isfinite(R.r.to_numpy())
    return R[keep].reset_index(drop=True)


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


def build(v):
    R = variant_rows(v); parts = []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        parts.append(X.assign(score=score(X), fam=f))
    A = pd.concat(parts, ignore_index=True)
    U = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    return top7(U.drop(columns="score"), U.score.to_numpy()), R


def rdd(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return (x.sum() / abs(mdd) if mdd < 0 else np.nan), mdd


BANDS = [0, 10, 15, 20, 1e9]; BNAMES = ["<$10", "$10–15", "$15–20", ">$20"]
out, bands, books = [], [], []
for v in VARS:
    B, R = build(v); print(v, "built", len(B), flush=True)
    books.append(B.assign(variant=v)[["variant", "i", "side", "entry_idx", "exit_idx", "entry_time", "d", "m", "r", "stop", "A", "fam", "score"]])
    opp = pd.Series(L[f"r_{v}"].to_numpy(), index=pd.MultiIndex.from_arrays([L.i, L.side]))
    B["r_opp"] = opp.reindex(list(zip(B.i, -B.side))).to_numpy()
    for w, ms in WINS.items():
        g = B[B.m.isin(ms)]; ds = [d for d in dates if pd.Period(d, "M") in ms]
        dR = g.groupby("d").r.sum().reindex(ds, fill_value=0.0)
        dUSD = (g.r * g.stop).groupby(g.d).sum().reindex(ds, fill_value=0.0)
        ps = [np.nanmean(np.where(np.random.default_rng(sd).random(len(g)) < .5, g.r_opp, g.r)) for sd in range(20)]
        rr, mdd = rdd(dR); ru, mddu = rdd(dUSD)
        dv = [d for d in ds if d <= V12_END]; b = dR.reindex(dv); vv = V12.reindex(dv, fill_value=0.0)
        k = b.std() / vv.std() if vv.std() > 0 else 0; mix, _ = rdd(0.5 * b + 0.5 * k * vv)
        out.append({"variant": v, "window": w, "trades/day": len(g) / len(ds), "R": g.r.mean(),
                    "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))), "totR": g.r.sum(), "skill": g.r.mean() - np.median(ps),
                    "maxDD R": mdd, "ret/DD": rr, "avg stop $": g.stop.mean(), "$ 0.01 lot": dUSD.sum(), "$ maxDD": mddu,
                    "$ worst day": dUSD.min(), "$ ret/DD": ru, "mix v1.2 ret/DD": mix,
                    "corr INTRA-5": dR.corr(I5.reindex(ds, fill_value=0.0))})
    c = pd.cut(B.A, BANDS, labels=BNAMES)
    bt = B.groupby(c, observed=False).r.agg(["size", "mean"]); bt.columns = ["n", "R"]
    bands.append(bt.assign(variant=v).reset_index().rename(columns={"A": "H1 ATR band"}))
T = pd.DataFrame(out); BT = pd.concat(bands, ignore_index=True)
pd.concat(books).to_parquet(P / "intra_f_stop_books.parquet")

# winner rule
sc = T.groupby("variant")["ret/DD"].min()
okR = T.groupby("variant").R.min() > 0
bw = BT.pivot(index="H1 ATR band", columns="variant", values="R"); bn = BT.pivot(index="H1 ATR band", columns="variant", values="n")
verdict = {}
for v in VARS:
    if v == "F15":
        continue
    bands_ok = all(bw.loc[b, v] >= bw.loc[b, "F15"] - 0.05 for b in bw.index if bn.loc[b, v] >= 300 and bn.loc[b, "F15"] >= 300)
    verdict[v] = {"score": sc[v], "≥ F15×1.10": sc[v] >= 1.10 * sc["F15"], "R>0 both": bool(okR[v]), "bands ok": bands_ok}
    verdict[v]["WINS"] = all([verdict[v]["≥ F15×1.10"], verdict[v]["R>0 both"], bands_ok])
VD = pd.DataFrame(verdict).T
cands = VD[VD.WINS]
winner = cands.score.astype(float).idxmax() if len(cands) else "F15"
md = ["# INTRA-F Phase STOP — adaptive stop ≤ $20 vs fixed $15 (TOP-7-6, skip stop/ATR < 0.6, news fix)\n",
      "Pre-registration: docs/INTRA_F.md (Phase STOP). One run. 2026 seen before → selection, not a clean test.\n",
      f"F15 score (min of the two ret/DD) = {sc['F15']:.2f}\n", T.round(3).to_markdown(index=False),
      "\n## R by H1 ATR band (2025-04 → 2026-11)\n", bw.round(3).to_markdown(), "\nn:\n", bn.to_markdown(),
      "\n## Winner rule\n", VD.to_markdown(), f"\n**WINNER: {winner}**"]
(config.REPORTS / "intra_f_stop.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
