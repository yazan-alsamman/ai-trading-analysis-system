"""E1 part 1: feature IC map on DEV (plan: gold_ai/plans/E1_PLAN.md section 2).

Run: python -m gold_ai.experiments.e1_ic   -> gold_ai/reports/e1_part1.txt
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd
from scipy import stats

from ..features.registry import FEATURES, NAMES, mirror
from ..periods import guard
from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .common import decisions, labels

PLAN = PKG / "plans" / "E1_PLAN.md"
FEAT = PKG / "datasets" / "features_v1"
H, M = 30, 1.5
MIN_ROWS = 200


def load_dev() -> pd.DataFrame:
    """One row per (DEV decision, side) at H30 m1.5, features in that side's view."""
    g = decisions()
    g = guard(g, through="DEV", time_col="t_dec", purpose="E1")
    g = g[g["period"] == "DEV"]
    lab = labels(H, g, cols=["g", "side", "m", "r_gross", "r_net", "reason"])
    lab = lab[(lab["m"] == M) & lab["g"].isin(g["g"])]
    F = pd.read_parquet(FEAT / "features.parquet").set_index("g")
    F = F.loc[F.index.isin(g["g"])]
    Fs = mirror(F)
    parts = []
    for side, view in ((1, F), (-1, Fs)):
        x = lab[lab["side"] == side]
        parts.append(x.join(view, on="g"))
    df = pd.concat(parts, ignore_index=True)
    t = g.set_index("g")["t_dec"]
    df["t_dec"] = t.reindex(df["g"]).to_numpy()
    df["month"] = pd.DatetimeIndex(df["t_dec"]).to_period("M").astype(str)
    return df


def monthly_ic(df: pd.DataFrame, target: str) -> pd.DataFrame:
    rows = {}
    for mth, x in df.groupby("month"):
        if len(x) >= MIN_ROWS:
            rows[mth] = x[NAMES].corrwith(x[target], method="spearman")
    return pd.DataFrame(rows).T          # months x features


def ic_table(df: pd.DataFrame, target: str = "r_gross") -> pd.DataFrame:
    out = {}
    for name, sub in (("pool", df), ("buy", df[df.side == 1]), ("sell", df[df.side == -1])):
        ic = monthly_ic(sub, target)
        t = ic.mean() / (ic.std(ddof=1) / np.sqrt(ic.notna().sum()))
        out[(name, "ic")] = ic.mean()
        out[(name, "t")] = t
        out[(name, "p")] = 2 * stats.t.sf(t.abs(), ic.notna().sum() - 1)
    tab = pd.DataFrame(out)
    p = pd.concat([tab[(s, "p")] for s in ("pool", "buy", "sell")])
    q = stats.false_discovery_control(p.fillna(1).to_numpy(), method="bh")
    n = len(tab)
    for k, s in enumerate(("pool", "buy", "sell")):
        tab[(s, "q")] = q[k * n:(k + 1) * n]
    return tab


def yearly_sign(df: pd.DataFrame, target: str = "r_gross") -> pd.DataFrame:
    df = df.assign(year=pd.DatetimeIndex(df["t_dec"]).year)
    return pd.DataFrame({y: x[NAMES].corrwith(x[target], method="spearman")
                         for y, x in df.groupby("year")})


def quintile_spread(df: pd.DataFrame, target: str = "r_gross") -> pd.Series:
    pct = df.groupby("month")[NAMES].rank(pct=True)
    q = np.ceil(pct * 5)
    y = df[target].to_numpy()
    return pd.Series({f: y[(q[f] == 5).to_numpy()].mean() - y[(q[f] == 1).to_numpy()].mean() for f in NAMES})


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E1_part1", "started", plan=plan_sha[:12])
    df = load_dev()
    cost = float((df["r_gross"] - df["r_net"]).mean())
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print(f"E1 part 1 -- feature IC map. DEV only. H={H} m={M}. plan sha {plan_sha[:12]}")
        print(f"rows={len(df):,} (buy {int((df.side == 1).sum()):,}, sell {int((df.side == -1).sum()):,}); "
              f"months={df.month.nunique()}; mean cost per trade = {cost:.4f}R")

        # 2.5 chance check first: shuffled target within month
        rng = np.random.default_rng(0)
        sh = df.copy()
        sh["r_gross"] = sh.groupby("month")["r_gross"].transform(lambda s: rng.permutation(s.to_numpy()))
        tsh = ic_table(sh)
        n_sh = int(sum((tsh[(s, "q")] < 0.05).sum() for s in ("pool", "buy", "sell")))
        print(f"\n[2.5] shuffled-target check: BH discoveries = {n_sh} (expected 0-2; >5 means the method is broken)")

        tab = ic_table(df)
        ys = yearly_sign(df)
        qs = quintile_spread(df)
        pool_sign = np.sign(tab[("pool", "ic")])
        same_years = (np.sign(ys).eq(pool_sign, axis=0)).sum(axis=1)
        res = pd.DataFrame({
            "group": [FEATURES[f]["group"] for f in NAMES],
            "ic_pool": tab[("pool", "ic")], "t_pool": tab[("pool", "t")], "q_pool": tab[("pool", "q")],
            "ic_buy": tab[("buy", "ic")], "ic_sell": tab[("sell", "ic")],
            "yrs_same": same_years, "q5_q1": qs}, index=NAMES)
        res["stable"] = ((res.q_pool < 0.05) & (np.sign(res.ic_buy) == pool_sign)
                         & (np.sign(res.ic_sell) == pool_sign) & (res.yrs_same >= 6))
        res["econ"] = res["q5_q1"].abs() / 2 > cost
        pd.set_option("display.width", 220)
        print("\n[2.1-2.4] all features, sorted by |t_pool| (IC = mean monthly Spearman vs r_gross)")
        print(res.reindex(res.t_pool.abs().sort_values(ascending=False).index).round(4).to_string())
        print(f"\nBH discoveries (q<0.05): pool={int((res.q_pool < 0.05).sum())}, "
              f"buy={int((tab[('buy', 'q')] < 0.05).sum())}, sell={int((tab[('sell', 'q')] < 0.05).sum())}")
        st = res[res.stable]
        print(f"STABLE features: {len(st)} -> {list(st.index)}")
        print(f"stable AND economically relevant alone (|q5-q1|/2 > {cost:.4f}): {list(st[st.econ].index)}")
        print("\nyearly IC (r_gross, pooled) for stable features:")
        print(ys.loc[st.index].round(4).to_string() if len(st) else "(none)")
        net = ic_table(df, "r_net")
        print("\nsecondary: top 10 by |t| vs r_net (cost features are expected here mechanically)")
        print(net[("pool", "t")].abs().sort_values(ascending=False).head(10).round(2).to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "e1_part1.txt").write_text(text, encoding="utf-8")
    (REPORTS / "e1_stable.json").write_text(json.dumps(list(st.index)), encoding="utf-8")
    log_run("E1_part1", "ok", plan=plan_sha[:12], stable=len(st), shuffled_discoveries=n_sh)
    print(text)


if __name__ == "__main__":
    main()
