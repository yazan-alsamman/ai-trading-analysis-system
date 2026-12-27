"""OPP-1 evaluation (spec research_v3/experiments/registered/OPP-1.md). Reads data/processed/opp1_candidates.parquet."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from opp_engine import REGIME_FEATS  # noqa: E402

C = pd.read_parquet(ROOT / "data" / "processed" / "opp1_candidates.parquet")
C["day"] = pd.to_datetime(C.day)
PERIODS = {"2019-21": (2019, 2021), "2022-23": (2022, 2023), "2024-25": (2024, 2025), "2026": (2026, 2026)}
ALL_FEATS = ["brain_id", "side"] + REGIME_FEATS + ["stop_A", "hour_ny", "body_s", "cloc_s", "bar_A", "spread_A",
                                                   "pdh_s", "pdl_s"]
SETS = {"META": ALL_FEATS,
        "META-NOREG": [f for f in ALL_FEATS if f not in REGIME_FEATS],
        "META-REGONLY": ["brain_id", "side"] + REGIME_FEATS}
RNG = np.random.default_rng(7)
OUTMD = ROOT / "research_v3" / "tracks" / "opportunity_engine" / "OPP-1_numbers.md"
lines: list[str] = []


def say(s=""):
    print(s)
    lines.append(s)


def period_of(y):
    for k, (a, b) in PERIODS.items():
        if a <= y <= b:
            return k
    return None


C["period"] = C.year.map(period_of)


def daily(t: pd.DataFrame, col="r") -> pd.Series:
    return t.groupby("day")[col].sum()


def stats(t: pd.DataFrame, col="r") -> dict:
    if len(t) == 0:
        return dict(n=0, per_day=0, R=np.nan, t=np.nan, sum=0, sharpe=np.nan, dd=0, ret_dd=np.nan, win=np.nan)
    d = daily(t, col)
    ndays = C[C.period == t.period.iloc[0]].day.nunique() if "period" in t else len(d)
    eq = d.cumsum()
    dd = (eq - eq.cummax()).min()
    sh = d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan
    return dict(n=len(t), per_day=len(t) / max(ndays, 1), R=t[col].mean(),
                t=d.mean() / d.std() * np.sqrt(len(d)) if d.std() > 0 else np.nan,
                sum=t[col].sum(), sharpe=sh, dd=dd, ret_dd=t[col].sum() / -dd if dd < 0 else np.nan,
                win=(t[col] > 0).mean())


def boot_p(diff_by_day: pd.Series, n=2000) -> float:
    v = diff_by_day.to_numpy()
    m = np.array([RNG.choice(v, len(v)).mean() for _ in range(n)])
    return (m <= 0).mean()


def table(rows: list[dict], cols) -> None:
    df = pd.DataFrame(rows)
    say(df[cols].to_markdown(index=False, floatfmt=".3f"))
    say()


# ------------------------------------------------------------------ 1. brains alone + placebo A
say("## 1. Brains alone (ALL candidates) and placebo A (random side, same times)")
rows = []
for br in ["TC", "LR", "VE"]:
    for p in PERIODS:
        t = C[(C.brain == br) & (C.period == p)]
        s = stats(t)
        pa = 0.5 * (t.r + t.r_opp)
        diff = (t.r - pa).groupby(t.day).sum()
        rows.append(dict(brain=br, period=p, n=s["n"], per_day=s["per_day"], R=s["R"], R_gross=t.r_gross.mean(),
                         placeboA=pa.mean(), edge_vs_A=(t.r - pa).mean(), p_boot=boot_p(diff),
                         R_cost2=t.r_cost2.mean()))
table(rows, ["brain", "period", "n", "per_day", "R", "R_gross", "placeboA", "edge_vs_A", "p_boot", "R_cost2"])
G1 = {r["brain"]: (r["edge_vs_A"] > 0 and r["p_boot"] < 0.05) for r in rows if r["period"] == "2019-21"}
say(f"G1 (discovery 2019-21, edge vs placebo A > 0, p<0.05): {G1}")
say()

# ------------------------------------------------------------------ 2. regime table + router
say("## 2. Regime table (mean net R by brain × regime)")
reg = C[C.period.notna()].pivot_table(index=["brain", "regime"], columns="period", values="r", aggfunc=["mean", "size"])
say(reg.round(3).to_markdown())
say()
disc = C[C.period == "2019-21"].groupby(["brain", "regime"]).r.mean()
ON = set(disc[disc > 0].index)
say(f"Router ON cells (discovery mean R > 0): {sorted(ON) if ON else 'NONE'}")
C["route_on"] = [(b, r) in ON for b, r in zip(C.brain, C.regime)]
say()

# ------------------------------------------------------------------ 3. meta-labeling walk-forward
say("## 3. Meta-labeling (LightGBM regression on net R, 3 seeds, yearly walk-forward)")
PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=200,
              feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1)
for name, feats in SETS.items():
    C[f"pred_{name}"] = np.nan
    C[f"sel_{name}"] = False
    for Y in range(2019, 2027):
        y0 = pd.Timestamp(f"{Y}-01-01", tz="UTC")
        tr = C[(C.year < Y) & (pd.to_datetime(C.exit_time, utc=True) < y0)]
        te = C.year == Y
        yv = tr.r.clip(-1.5, 4.0)
        ptr = np.zeros(len(tr))
        pte = np.zeros(te.sum())
        for seed in range(3):
            m = lgb.train({**PARAMS, "seed": seed}, lgb.Dataset(tr[feats], yv, categorical_feature=["brain_id"]),
                          num_boost_round=300)
            ptr += m.predict(tr[feats]) / 3
            pte += m.predict(C.loc[te, feats]) / 3
        thr = max(np.quantile(ptr, 0.80), 0.0)
        C.loc[te, f"pred_{name}"] = pte
        C.loc[te, f"sel_{name}"] = pte >= thr

# ------------------------------------------------------------------ 4. books
BOOKS = {"ALL": lambda d: d, "ROUTE": lambda d: d[d.route_on]}
for name in SETS:
    BOOKS[name] = (lambda n: (lambda d: d[d[f"sel_{n}"]]))(name)


def placebo_B(pool: pd.DataFrame, pick: pd.DataFrame, n=200) -> np.ndarray:
    """Random selection, same count per (day, brain), from the same day's pool."""
    g = pool.groupby(["day", "brain"]).ngroup().to_numpy()
    pc = pick.groupby(["day", "brain"]).size()
    need = pc.reindex(pd.MultiIndex.from_arrays([pool.day, pool.brain])).fillna(0).to_numpy()
    r = pool.r.to_numpy()
    out = np.zeros(n)
    for j in range(n):
        rank = pd.Series(RNG.random(len(pool))).groupby(g).rank(method="first").to_numpy()
        out[j] = r[rank <= need].mean()
    return out


say("## 4. Books by period (net R per trade, FxPro costs; R_cost2 = ×2 costs)")
rows = []
BK = {}
for scope in ["POOLED", "TC", "LR", "VE"]:
    base = C if scope == "POOLED" else C[C.brain == scope]
    for bname, fn in BOOKS.items():
        for p in ["2019-21", "2022-23", "2024-25", "2026"]:
            pool = base[base.period == p]
            t = fn(pool)
            s = stats(t)
            row = dict(scope=scope, book=bname, period=p, **s, R_cost2=t.r_cost2.mean() if len(t) else np.nan)
            if bname != "ALL" and len(t) >= 20 and len(t) < len(pool):
                pb = placebo_B(pool, t)
                row["plcB_mean"], row["plcB_q95"] = pb.mean(), np.quantile(pb, 0.95)
            rows.append(row)
            BK[(scope, bname, p)] = t
table(rows, ["scope", "book", "period", "n", "per_day", "R", "t", "sum", "sharpe", "dd", "ret_dd", "win", "R_cost2",
             "plcB_mean", "plcB_q95"])
R = pd.DataFrame(rows).set_index(["scope", "book", "period"])

# ------------------------------------------------------------------ 5. gates
say("## 5. Gates")
G = {}
for scope in ["POOLED", "TC", "LR", "VE"]:
    g_reg = all(R.loc[(scope, "ROUTE", p), "R"] > R.loc[(scope, "ALL", p), "R"]
                and R.loc[(scope, "ROUTE", p), "R"] > R.loc[(scope, "ROUTE", p)].get("plcB_q95", np.inf)
                for p in ["2022-23", "2024-25"]) if R.loc[(scope, "ROUTE", "2022-23"), "n"] > 0 else False
    g_meta = all(R.loc[(scope, "META", p), "R"] > 0
                 and R.loc[(scope, "META", p), "R"] > R.loc[(scope, "META", p)].get("plcB_q95", np.inf)
                 and R.loc[(scope, "META", p), "R"] >= np.nan_to_num(R.loc[(scope, "ROUTE", p), "R"], nan=-9)
                 for p in ["2022-23", "2024-25"])
    g_abl = all(R.loc[(scope, "META", p), "R"] - R.loc[(scope, "META-NOREG", p), "R"] > 0
                for p in ["2022-23", "2024-25"])
    G[scope] = dict(G2_REG=g_reg, G2_META=g_meta, G2_ABL=g_abl)
say(pd.DataFrame(G).T.to_markdown())
say()

# ------------------------------------------------------------------ 6. placebo C on META books
say("## 6. Placebo C for META (same day + session random M5 time, same side/stop in A/TP rules; 30 draws)")
m5 = pd.read_parquet(ROOT / "data" / "processed" / "opp1_m5.parquet")
m5["day"] = pd.to_datetime(m5.day)
m5 = m5[~((m5.hour_ny >= 15.92) & (m5.hour_ny < 18.0))].dropna(subset=["A"]).reset_index(drop=True)
m5["session"] = np.select([m5.hour_ny >= 18, m5.hour_ny < 3, m5.hour_ny < 8], ["ASIA", "ASIA", "LDN"], "NY")
from opp_engine import BRAINS, day_end, load_m1  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402

m1 = load_m1()
m1 = m1[m1.index < pd.Timestamp("2026-11-05 22:00", tz="UTC")]
grp = {k: g.index.to_numpy() for k, g in m5.groupby(["day", "session"])}
pick = C[C.sel_META & C.period.notna()]
NDRAW = 30
orders = []
for j in range(NDRAW):
    rows_i = np.array([RNG.choice(grp[(d, s)]) if (d, s) in grp else -1 for d, s in zip(pick.day, pick.session)])
    ok = rows_i >= 0
    o = pd.DataFrame({"ts": m5.last_ts.to_numpy()[rows_i[ok]], "side": pick.side.to_numpy()[ok],
                      "sl_dist": pick.stop_A.to_numpy()[ok] * m5.A.to_numpy()[rows_i[ok]],
                      "tp_r": pick.brain.map({k: v["tp"] for k, v in BRAINS.items()}).to_numpy()[ok],
                      "time_stop_bars": pick.brain.map({k: v["tstop"] for k, v in BRAINS.items()}).to_numpy()[ok],
                      "period": pick.period.to_numpy()[ok], "brain": pick.brain.to_numpy()[ok], "draw": j})
    orders.append(o)
O = pd.concat(orders, ignore_index=True)
O["force_exit_ts"] = day_end(O.ts)
T = simulate(m1, O, GOLD_FXPRO_RAW)
T = T[T.filled]
rows = []
for p in ["2019-21", "2022-23", "2024-25", "2026"]:
    for scope in ["POOLED", "TC", "LR", "VE"]:
        q = T[(T.period == p) & ((T.brain == scope) | (scope == "POOLED"))].groupby("draw").r.mean()
        act = R.loc[(scope, "META", p), "R"]
        rows.append(dict(scope=scope, period=p, META_R=act, plcC_mean=q.mean(), plcC_q95=q.quantile(0.95),
                         beats=act > q.quantile(0.95)))
table(rows, ["scope", "period", "META_R", "plcC_mean", "plcC_q95", "beats"])

# ------------------------------------------------------------------ 7. portfolio vs TRIAD
say("## 7. Portfolio value vs TRIAD (daily, books at 0.5 weight on TRIAD-2 = LEVELS+TREND)")
TD = pd.read_parquet(ROOT / "research_v3" / "portfolio" / "attribution" / "triad_daily_2019_2026.parquet")
TD.index = pd.to_datetime(TD.index)
rows = []
for scope in ["POOLED", "TC", "LR", "VE"]:
    for bname in ["META", "ROUTE"]:
        for p in ["2022-23", "2024-25", "2026"]:
            t = BK[(scope, bname, p)]
            a, b_ = PERIODS[p]
            base = TD[(TD.index.year >= a) & (TD.index.year <= b_)].TRIAD2
            bd = daily(t).reindex(base.index).fillna(0.0) if len(t) else base * 0
            comb = base + 0.5 * bd

            def sr(x):
                return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan

            def rdd(x):
                eq = x.cumsum()
                dd = (eq - eq.cummax()).min()
                return x.sum() / -dd if dd < 0 else np.nan
            rows.append(dict(scope=scope, book=bname, period=p, corr=bd.corr(base) if bd.std() > 0 else np.nan,
                             sharpe_T2=sr(base), sharpe_comb=sr(comb), retdd_T2=rdd(base), retdd_comb=rdd(comb),
                             losing_day_contrib=bd[base < 0].sum()))
table(rows, ["scope", "book", "period", "corr", "sharpe_T2", "sharpe_comb", "retdd_T2", "retdd_comb",
             "losing_day_contrib"])

# ------------------------------------------------------------------ 8. feature importance (learning only)
say("## 8. What the META model uses (gain importance, model trained on 2016–2023)")
tr = C[C.year <= 2023]
m = lgb.train({**PARAMS, "seed": 0}, lgb.Dataset(tr[ALL_FEATS], tr.r.clip(-1.5, 4.0), categorical_feature=["brain_id"]),
              num_boost_round=300)
imp = pd.Series(m.feature_importance("gain"), index=ALL_FEATS).sort_values(ascending=False)
say((imp / imp.sum()).round(3).to_frame("gain_share").to_markdown())
say()

shas = {p: hashlib.sha256((ROOT / "scripts" / p).read_bytes()).hexdigest()[:16]
        for p in ["opp_engine.py", "opp_engine_eval.py"]}
say(f"script sha256: {shas}")
OUTMD.write_text("# OPP-1 numbers\n\n" + "\n".join(lines), encoding="utf-8")
C.to_parquet(ROOT / "data" / "processed" / "opp1_scored.parquet")
