"""INTRA-F with the six's stops (docs/INTRAF_SIXSTOPS.md): arm F machine retrained per stop (BASE $15 / PIV ATR(14,1h) /
LVL 0.75 × ATR(14,4h)). usage: python scripts/intraf_sixstops.py --window design|test [--variants PIV LVL]
Writes reports/intraf_sixstops_<window>.md."""
import argparse
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--window", choices=["design", "test"], required=True)
ap.add_argument("--variants", nargs="+", default=["PIV", "LVL"]); a = ap.parse_args()
P = config.DATA / "processed"; LAB = P / "intraf_sixstops_labels.parquet"
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
if a.window == "design":
    SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M"); END = "2026-01-01"
else:
    SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2026-01", "2026-11", freq="M"); END = "2026-11-06"
D = load(); bars = D["bars"]; idx = bars.index
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
assert (L2.i.to_numpy() == R0.i.to_numpy()).all()
R0["A"] = 15.0 / R0.stop_atr


def wilder_htf(rule):
    g = bars.resample(rule, label="left", closed="left").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    pc = g.close.shift(); tr = np.maximum(g.high - g.low, np.maximum((g.high - pc).abs(), (g.low - pc).abs()))
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    close_t = (g.index + pd.Timedelta(rule)).asi8
    k = np.searchsorted(close_t, (idx[R0.i.to_numpy()] + pd.Timedelta(minutes=1)).asi8, side="right") - 1   # last completed bar
    return np.where(k >= 0, atr.to_numpy()[np.maximum(k, 0)], np.nan)


STOPF = {"BASE": lambda: np.full(len(R0), 15.0), "PIV": lambda: wilder_htf("1h"), "LVL": lambda: 0.75 * wilder_htf("4h")}
if not LAB.exists():
    i = R0.i.to_numpy(); cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"i": i, "side": R0.side.to_numpy()})
    for v in ("PIV", "LVL"):
        st = STOPF[v](); ok = np.isfinite(st) & (st > 0)
        t = simulate(bars, pd.DataFrame({"ts": idx[i[ok]], "side": R0.side.to_numpy()[ok], "entry_type": "market", "sl_dist": st[ok],
                                         "force_exit_ts": fe[ok]}), COST)
        r = np.full(len(R0), np.nan); x = np.full(len(R0), np.nan); r[ok] = t.r.to_numpy(); x[ok] = t.exit_idx.to_numpy()
        out[f"r_{v}"] = r; out[f"x_{v}"] = x; out[f"st_{v}"] = st; print(v, "labels", flush=True)
    out.to_parquet(LAB)
LB = pd.read_parquet(LAB)
# consensus features (arm F), identical to scripts/intra_fx_armf.py
import json  # noqa: E402
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet")
S = S[S.family.isin(json.loads((P / "intra_fx_families_kept_parity.json").read_text()))]
sig_t = R0.entry_time.dt.as_unit("ns").astype("int64").to_numpy()
for g in intraf.GROUPS:
    for sd in (1.0, -1.0):
        tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
        R0[f"_c{g}{int(sd)}"] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
for g in intraf.GROUPS:
    R0[f"same_{g}"] = np.where(R0.side > 0, R0[f"_c{g}1"], R0[f"_c{g}-1"]); R0[f"opp_{g}"] = np.where(R0.side > 0, R0[f"_c{g}-1"], R0[f"_c{g}1"])
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]


def variant_rows(v):
    R = R0.copy()
    if v == "BASE":
        st = np.full(len(R), 15.0); R["r"] = L2.r_F15.to_numpy(); R["exit_idx"] = L2.x_F15.to_numpy()
    else:
        st = LB[f"st_{v}"].to_numpy(); R["r"] = LB[f"r_{v}"].to_numpy(); R["exit_idx"] = LB[f"x_{v}"].to_numpy()
    R["stop_atr"] = st / R.A; R["noise"] = R0.noise * 15.0 / st; R["inv"] = R0.inv * 15.0 / st
    keep = (R.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(R.r.to_numpy()) & (R.entry_time < END)
    R = R[keep].reset_index(drop=True)
    R["exit_time"] = idx[np.clip(R.exit_idx.to_numpy().astype(np.int64), 0, len(idx) - 1)]
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    return R


def score(X):
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(X), np.nan)
        for M in SCORED:
            ms = M.start_time.tz_localize("UTC")
            tr = ((X.m >= M - 12) & (X.m < M) & (X.exit_time < ms)).to_numpy(); te = (X.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, intraf.FEAT], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, intraf.FEAT])
        ps.append(q)
    return np.nanmean(np.vstack(ps), axis=0)


def build(v):
    R = variant_rows(v); parts = []
    for f in SIX:
        g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
        X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        parts.append(X.assign(score=score(X)))
    A = pd.concat(parts, ignore_index=True)
    U = A.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True); p = U.score.to_numpy()
    tdays = R.groupby("m").d.nunique(); sel = np.zeros(len(U), bool)
    for M in TRADED:
        prevm = [M - 3, M - 2, M - 1]; prev = U.m.isin(prevm).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        nd = int(tdays.reindex(prevm).fillna(0).sum())
        sel |= (U.m == M).to_numpy() & np.isfinite(p) & (p >= np.quantile(p[prev], 1 - min(7 * nd / prev.sum(), 1.0)))
    B = U[sel].sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    return B[B.m.isin(TRADED)], R


rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
lo = TRADED[0].start_time.date(); hi = min(pd.Timestamp(END).date() - pd.Timedelta(days=1), TRADED[-1].end_time.date())
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) if lo <= d <= hi)
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0)


def st(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return x.mean() / x.std() * np.sqrt(252), x.sum() / abs(mdd)


out, base_d = [], None
for v in ["BASE"] + a.variants:
    B, R = build(v); print(v, "built", len(B), flush=True)
    lab = pd.Series(R.r.to_numpy(), index=pd.MultiIndex.from_arrays([R.i, R.side]))
    ps = [np.nanmean(lab.reindex(list(zip(B.i, np.where(np.random.default_rng(s).random(len(B)) < .5, -B.side, B.side)))).to_numpy())
          for s in range(20)]
    d = B.groupby("d").r.sum().reindex(DATES, fill_value=0.0)
    if base_d is None:
        base_d = d
    ds = d * (base_d.std() / d.std())
    sh, rdd = st(0.25 * ds + 0.5 * I5 + V12)
    out.append({"variant": v, "picks/day": len(B) / len(DATES), "R": B.r.mean(), "t": B.r.mean() / (B.r.std() / np.sqrt(len(B))),
                "skill": B.r.mean() - np.median(ps), "avg stop $": (15.0 if v == "BASE" else np.nan), "book Sharpe": st(d)[0],
                "book ret/DD": st(d)[1], "portfolio Sharpe": sh, "portfolio ret/DD": rdd, "corr with BASE": d.corr(base_d)})
T = pd.DataFrame(out)
for k, v in enumerate(["BASE"] + a.variants):
    if v != "BASE":
        T.loc[k, "avg stop $"] = float(np.nanmean(LB[f"st_{v}"][(R0.entry_time >= pd.Timestamp(lo).tz_localize("UTC")).to_numpy()]))
b0 = T.iloc[0]
T["PASS"] = [None] + [bool(r["portfolio Sharpe"] > b0["portfolio Sharpe"] and r["portfolio ret/DD"] > b0["portfolio ret/DD"] and r.skill >= 0.05)
                      for _, r in T.iloc[1:].iterrows()]
md = [f"# INTRA-F with the six's stops — {a.window} ({TRADED[0]} → {hi})\n", "Pre-registration: docs/INTRAF_SIXSTOPS.md. One run.\n",
      T.round(3).to_markdown(index=False)]
(config.REPORTS / f"intraf_sixstops_{a.window}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
