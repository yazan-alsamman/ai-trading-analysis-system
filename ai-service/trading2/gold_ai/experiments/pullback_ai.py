"""AI filter on the trader-version pullback baskets (plan gold_ai/plans/PULLBACK_AI_FILTER_PLAN.md, frozen).

Run: python -m gold_ai.experiments.pullback_ai build    (baskets + features + leak test)
     python -m gold_ai.experiments.pullback_ai train    (walk-forward, ceiling, evaluation)
"""
from __future__ import annotations

import sys

import lightgbm as lgb
import numba
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .cand_families2 import trend_sign
from .cand_lab import entries_ok, load
from .mp_features import market_context, market_features
from .mp_setup import setup_context, setup_features
from .mp_train import PARAMS
from .mp_xmkt import ceiling
from .pullback import leg_arrays, stats
from .pullback_trader import basket, find_setups
from .zones_build import wilder_atr_h1

PLAN = PKG / "plans" / "PULLBACK_AI_FILTER_PLAN.md"
OUT = PKG / "datasets" / "pullback_ai"
SEEDS, W, CLIP = (1, 2, 3), 12, (-3.0, 3.0)
P24, P18 = ("2024-01-01", "2026-12-31"), ("2018-01-01", "2023-12-31")
LABELS = {"A_e1e2": True, "B_e1only": False}


@numba.njit(cache=True)
def run_last(o, h, l, spr, t, flat, ms, ss, stops, l2s, tgts, use2, comm):
    n = len(ms)
    R = np.full(n, np.nan); r1 = np.full(n, np.nan); r2 = np.full(n, np.nan)
    ne = np.zeros(n, np.int64); last = np.full(n, -1, np.int64)
    for q in range(n):
        res = basket(o, h, l, spr, t, flat, ms[q], ss[q], stops[q], l2s[q], tgts[q], use2, comm)
        R[q], r1[q], r2[q], ne[q], last[q] = res[0], res[1], res[2], res[3], res[4]
    return R, r1, r2, ne, last


@numba.njit(cache=True)
def ages(h, l, ms, ss, A, B):
    """Minutes since B (the extreme) and since A (the move start), searching back from m."""
    n = len(ms)
    bA = np.full(n, np.nan); bB = np.full(n, np.nan)
    for q in range(n):
        m, s = ms[q], ss[q]
        iB = -1
        for x in range(m, max(m - 400, -1), -1):
            if (s > 0 and h[x] == B[q]) or (s < 0 and l[x] == B[q]):
                iB = x
                break
        if iB < 0:
            continue
        bB[q] = m - iB
        for x in range(iB, max(iB - 20000, -1), -1):
            if (s > 0 and l[x] == A[q]) or (s < 0 and h[x] == A[q]):
                bA[q] = m - x
                break
    return bA, bB


def basket_features(b: pd.DataFrame, d: pd.DataFrame, comm: float) -> pd.DataFrame:
    h, l, c = (b[x].to_numpy(np.float64) for x in ("high", "low", "close"))
    a = b["atr"].to_numpy()
    spr = b["spread_px"].to_numpy()
    m, s = d["m"].to_numpy(), d["side"].to_numpy()
    leg = s * (d["B"].to_numpy() - d["A"].to_numpy())
    risk = s * (c[m] - d["stop"].to_numpy())
    bA, bB = ages(h, l, m, s.astype(np.int64), d["A"].to_numpy(), d["B"].to_numpy())
    return pd.DataFrame({"leg_atr": leg / a[m], "risk_atr": risk / a[m], "cost_risk": (spr[m + 1] + comm) / risk,
                         "min_since_B": bB, "min_since_A": bA, "pb_entry": s * (d["B"].to_numpy() - c[m]) / leg,
                         "e2_atr": s * (c[m] - d["lvl2"].to_numpy()) / a[m],
                         "tgt_risk": s * (d["tgt"].to_numpy() - c[m]) / risk})


def recent(m: np.ndarray, last: np.ndarray, r: np.ndarray, n: int) -> np.ndarray:
    """Mean R of the last n baskets closed at or before minute m."""
    o = np.argsort(last, kind="stable")
    xs, rs = last[o], r[o]
    cs = np.r_[0.0, np.cumsum(rs)]
    k = np.searchsorted(xs, m, "right")
    k0 = np.maximum(k - n, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = (cs[k] - cs[k0]) / (k - k0)
    v[k - k0 < n] = np.nan
    return v


def all_features(b, d, comm):
    m, s = d["m"].to_numpy(), d["side"].to_numpy()
    return pd.concat([market_features(market_context(b), m, s), setup_features(setup_context(b), m, s),
                      basket_features(b, d, comm)], axis=1)


def build() -> None:
    sha = verify(PLAN)
    log_run("PULLBACK_AI_BUILD", "started", plan=sha[:12])
    OUT.mkdir(parents=True, exist_ok=True)
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64)
    t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    ok = entries_ok(b, np.arange(len(b)))
    d = find_setups(b, leg_arrays(b, 0.5), trend_sign(b, "4h"), ok, 0.25, False)
    args = (d.m.to_numpy(), d.side.to_numpy(), d.stop.to_numpy(), d.lvl2.to_numpy(), d.tgt.to_numpy())
    for lab, use2 in LABELS.items():
        R, r1, r2, ne, last = run_last(o, h, l, spr, t, flat, *args, use2, comm)
        d[f"R_{lab}"], d[f"r1_{lab}"], d[f"r2_{lab}"], d[f"ne_{lab}"], d[f"last_{lab}"] = R, r1, r2, ne, last
    d = d.dropna(subset=[f"R_{k}" for k in LABELS]).reset_index(drop=True)
    d["t"] = pd.to_datetime(b["tday"].to_numpy()[d.m.to_numpy() + 1])
    X = all_features(b, d, comm)
    for lab in LABELS:
        for n in (20, 100):
            X[f"recent{n}"] = np.nan  # placeholder, filled per label at train time
    X = X.drop(columns=["recent20", "recent100"])
    print(len(d), "baskets;", X.shape[1], "features; missing share > 5%:",
          X.isna().mean()[X.isna().mean() > 0.05].round(3).to_dict(), flush=True)

    # leak test: features from bars cut at 2025-03-14 12:00 (ATR recomputed), last 30 days before the cut
    k = int(b.index.searchsorted(pd.Timestamp("2025-03-14 12:00", tz="UTC")))
    bc = b.iloc[:k].copy()
    bc["atr"] = wilder_atr_h1(bc).reindex(bc.index, method="ffill").to_numpy()
    sel = d[(d.m < k - 2) & (d.m > k - 1440 * 30)]
    x1 = X.loc[sel.index].reset_index(drop=True)
    x2 = all_features(bc, sel.reset_index(drop=True), comm)
    diff = (x1 - x2).abs().max()
    bad = diff[diff > 1e-9]
    msg = f"leak test: {len(sel)} baskets | changed: {dict(bad.round(6)) if len(bad) else 'none'}"
    print(msg, flush=True)
    (REPORTS / "pullback_ai_build.txt").write_text(msg + "\n", encoding="utf-8")
    assert not len(bad), "LEAK"
    d.to_parquet(OUT / "baskets.parquet")
    X.to_parquet(OUT / "features.parquet")
    log_run("PULLBACK_AI_BUILD", "ok", plan=sha[:12], n=len(d))


def walk(X: pd.DataFrame, y: np.ndarray, month: pd.Series) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    pred, t90, t80 = (np.full(len(y), np.nan) for _ in range(3))
    for M in pd.period_range("2017-07", month.max(), freq="M"):
        tr = ((month >= M - W) & (month < M)).to_numpy()
        te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        p_te, p_tr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            p_te += mdl.predict(X[te]) / len(SEEDS)
            p_tr += mdl.predict(X[tr]) / len(SEEDS)
        pred[te], t90[te], t80[te] = p_te, np.quantile(p_tr, 0.9), np.quantile(p_tr, 0.8)
    return pred, t90, t80


def monthly_ic(t, p, r, per):
    q = pd.DataFrame({"m": t.dt.to_period("M"), "p": p, "r": r, "t": t})
    q = q[(q.t >= per[0]) & (q.t <= per[1]) & np.isfinite(q.p)]
    s = q.groupby("m").apply(lambda g: g["p"].corr(g["r"], method="spearman"), include_groups=False)
    return s.mean(), (s > 0).mean()


def train() -> None:
    sha = verify(PLAN)
    log_run("PULLBACK_AI_TRAIN", "started", plan=sha[:12])
    d = pd.read_parquet(OUT / "baskets.parquet")
    X0 = pd.read_parquet(OUT / "features.parquet")
    alld = pd.DatetimeIndex(sorted(pd.to_datetime(load()["tday"].unique())))
    month = d["t"].dt.to_period("M")
    lines, rows = [], []
    for lab in LABELS:
        r = d[f"R_{lab}"].to_numpy()
        X = X0.copy()
        for n in (20, 100):
            X[f"recent{n}"] = recent(d["m"].to_numpy(), d[f"last_{lab}"].to_numpy(), r, n)
        y = np.clip(r, *CLIP)
        cm, cs = ceiling(X, y, r, d["t"], P24)
        lines.append(f"[{lab}] ceiling IC 2024-26 (5-fold by weeks, 3 shuffles): {cm:.4f} +- {cs:.4f}")
        print(lines[-1], flush=True)
        pred, t90, t80 = walk(X, y, month)
        pd.DataFrame({"pred": pred, "t90": t90, "t80": t80}).to_parquet(OUT / f"preds_{lab}.parquet")
        q = pd.DataFrame({"R": r, "r1": d[f"r1_{lab}"], "r2": d[f"r2_{lab}"], "ne": d[f"ne_{lab}"],
                          "side": d["side"], "t": d["t"], "p": pred, "t90": t90, "t80": t80})
        for per_name, per in (("2024-26", P24), ("2018-23", P18)):
            ic_m, ic_pos = monthly_ic(q.t, q.p, q.R, per)
            lines.append(f"[{lab}] {per_name} monthly IC {ic_m:.4f}, positive months {ic_pos:.2f}")
            days = alld[(alld >= per[0]) & (alld <= per[1])]
            w = q[(q.t >= per[0]) & (q.t <= per[1]) & np.isfinite(q.p)]
            top10 = w[w.groupby(w.t.dt.to_period("M"))["p"].transform(lambda x: x >= x.quantile(0.9))]
            for rule, sel in (("all", w), ("thr90 (main)", w[w.p > w.t90]), ("thr80", w[w.p > w.t80]),
                              ("top10%/month (info)", top10)):
                rows.append({"label": lab, "period": per_name, "rule": rule, **stats(sel, days)})
        # random control for the main rule, 2024-26
        w = q[(q.t >= P24[0]) & np.isfinite(q.p)]
        sel = w[w.p > w.t90]
        cnt = sel.groupby(sel.t.dt.to_period("M")).size()
        wm = w.t.dt.to_period("M")
        rnd = []
        for k_ in range(50):
            g = np.random.default_rng(900 + k_)
            idx = np.concatenate([g.choice(np.flatnonzero((wm == M).to_numpy()), n_, replace=False)
                                  for M, n_ in cnt.items()]) if len(cnt) else np.array([], int)
            rnd.append(w.iloc[idx]["R"].mean())
        rnd = np.array(rnd)
        lines.append(f"[{lab}] main rule 2024-26 R/basket {sel['R'].mean():.4f} vs random same-count mean "
                     f"{rnd.mean():.4f} (best {rnd.max():.4f}); share random >= model {(rnd >= sel['R'].mean()).mean():.2f}")
        yr = sel.groupby(sel.t.dt.year)["R"].agg(["size", "mean"]).round(3)
        lines.append(f"[{lab}] main rule by year (2024+): {yr.to_dict('index')}")
        print("\n".join(lines[-4:]), flush=True)
    G = pd.DataFrame(rows)
    G.to_csv(REPORTS / "pullback_ai.csv", index=False)
    cols = ["label", "period", "rule", "baskets", "per_day", "win%", "R/basket", "total_R", "dSharpe", "days+%",
            "worst day", "worst month", "maxDD", "R buy", "R sell"]
    pd.set_option("display.width", 250)
    txt = "\n".join(lines + ["", G[cols].round(3).to_string(index=False)])
    (REPORTS / "pullback_ai.txt").write_text(txt, encoding="utf-8")
    print(txt)
    log_run("PULLBACK_AI_TRAIN", "ok", plan=sha[:12])


if __name__ == "__main__":
    {"build": build, "train": train}[sys.argv[1]]()
