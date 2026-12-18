"""E1 part 2: simple rule baselines and sampling schemes on DEV (plan: E1_PLAN.md section 3).

Run after e1_ic (needs reports/e1_stable.json): python -m gold_ai.experiments.e1_rules
-> gold_ai/reports/e1_part2.txt
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numba
import numpy as np
import pandas as pd
from scipy import stats

from ..data.bars import asof, load_m1
from ..labeling.sampler import atr_m15, prepare_bars
from ..registry import log_run, verify
from ..settings import REPORTS
from .common import decisions
from .e1_ic import H, PLAN, load_dev, monthly_ic

ONE_MIN = 60 * 10**9


@numba.njit(cache=True)
def _cusum(dc, sig, tday, h):
    n = len(dc)
    ev = np.zeros(n, np.int8)
    sp = 0.0
    sm = 0.0
    for k in range(1, n):
        if tday[k] != tday[k - 1]:
            sp = 0.0
            sm = 0.0
            continue
        if not (sig[k] > 0):
            continue
        z = dc[k] / sig[k]
        sp = max(0.0, sp + z)
        sm = min(0.0, sm + z)
        if sp >= h:
            ev[k] = 1
            sp = 0.0
            sm = 0.0
        elif sm <= -h:
            ev[k] = -1
            sp = 0.0
            sm = 0.0
    return ev


def cusum_side(b: pd.DataFrame, dec: pd.DataFrame, h: float) -> pd.Series:
    """Direction of the last CUSUM event mapped to each decision (0 = none). dec: g, i (positions in b)."""
    t_close = b.index + pd.Timedelta(minutes=1)
    sig = asof(t_close, atr_m15(b), ["atr"])["atr"].to_numpy(np.float64)
    tday = pd.factorize(b["tday"])[0].astype(np.int64)
    ev = _cusum(b["close"].diff().fillna(0).to_numpy(np.float64), sig, tday, h)
    k = np.flatnonzero(ev)
    i = dec["i"].to_numpy()
    p = np.searchsorted(i, k, side="left")                 # first decision with i >= event bar
    ok = p < len(i)
    k, p = k[ok], p[ok]
    tt = b.index.as_unit("ns").asi8
    ok = ((tt[i[p]] - tt[k]) <= 4 * ONE_MIN) & (tday[i[p]] == tday[k])
    side = pd.Series(ev[k[ok]], index=p[ok]).groupby(level=0).last()   # last event before the decision
    out = np.zeros(len(i), np.int8)
    out[side.index.to_numpy()] = side.to_numpy()
    return pd.Series(out, index=dec["g"].to_numpy())


def trailing_q67(day_vals: pd.Series, days: np.ndarray) -> pd.Series:
    """Per trading day: 67th pct of vol_regime over the previous 250 days (>= 60 days), else NaN."""
    by_day = {d: x.dropna().to_numpy() for d, x in day_vals.groupby(level=0)}
    thr = {}
    for k, d in enumerate(days):
        prev = [by_day[x] for x in days[max(0, k - 250):k] if x in by_day]
        thr[d] = np.quantile(np.concatenate(prev), 0.67) if len(prev) >= 60 else np.nan
    return pd.Series(thr)


def daily_metrics(tr: pd.DataFrame, days: np.ndarray, gold_day: pd.Series) -> dict:
    d = tr.groupby("tday")["r_net"].sum().reindex(days, fill_value=0.0)
    dg = tr.groupby("tday")["r_gross"].sum().reindex(days, fill_value=0.0)
    yr = pd.Series(pd.to_datetime(days).year, index=days)
    top10 = []
    for y, x in d.groupby(yr.to_numpy()):
        s = x.sum()
        top10.append(x.nlargest(10).sum() / s if s > 0 else np.nan)
    cum = d.cumsum().to_numpy()
    under = cum < np.maximum.accumulate(cum)
    longest, run = 0, 0
    for u in under:
        run = run + 1 if u else 0
        longest = max(longest, run)
    keep = d[d < d.quantile(0.9)]
    mth = d.groupby(pd.to_datetime(days).to_period("M")).sum()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if d.std() > 0 else np.nan
    return {
        "trades/day": len(tr) / len(days), "meanR_net": tr["r_net"].mean(), "meanR_gross": tr["r_gross"].mean(),
        "sharpe_net": d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan,
        "sharpe_gross": dg.mean() / dg.std() * np.sqrt(252) if dg.std() > 0 else np.nan,
        "pos_days%": (d > 0).mean() * 100, "pos_months%": (mth > 0).mean() * 100,
        "median_day": d.median(), "top10_share": np.nanmean(top10), "yrs_sum<=0": int(np.isnan(top10).sum()),
        "R_wo_top10%": keep.sum(), "max_underwater_d": longest,
        "corr_gold": d.corr(gold_day.reindex(days)), "t": t,
        "p_one_sided": stats.t.sf(t, len(d) - 1) if np.isfinite(t) else np.nan,
    }


def holm(p: pd.Series) -> pd.Series:
    order = p.sort_values().index
    m = len(p)
    adj, run = {}, 0.0
    for k, name in enumerate(order):
        run = max(run, min(1.0, (m - k) * p[name]))
        adj[name] = run
    return pd.Series(adj)[p.index]


def main() -> None:
    t0 = time.time()
    plan_sha = verify(PLAN)
    log_run("E1_part2", "started", plan=plan_sha[:12])
    stable = json.loads((REPORTS / "e1_stable.json").read_text(encoding="utf-8"))
    df = load_dev()
    b = prepare_bars(load_m1(through="DEV"))
    dec = decisions()
    dec = dec[(dec["period"] == "DEV") & dec["g"].isin(df["g"])].sort_values("i")
    days = np.sort(dec["tday"].unique())
    dd = df                                              # load_dev rows already carry tday and j
    buy = dd[dd.side == 1].set_index("g")
    gold_day = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])

    rng = np.random.default_rng(0)
    sig60, sig15 = np.sign(buy["ret_60"]), np.sign(buy["ret_15"])
    thr = trailing_q67(buy.set_index("tday")["vol_regime"], days)
    hi_vol = buy["vol_regime"] >= thr.reindex(buy["tday"]).to_numpy()
    cus = {h: cusum_side(b, dec, h) for h in (1.0, 2.0)}
    rules = {
        "R1 always BUY": pd.Series(1, index=buy.index),
        "R2 always SELL": pd.Series(-1, index=buy.index),
        "R3 random dir": pd.Series(rng.choice([-1, 1], len(buy)), index=buy.index),
        "R4 mom60": sig60,
        "R5 rev15": -sig15,
        "R6 mom60+hivol": sig60.where(hi_vol, 0),
        "R7 mom60+adx>=.25": sig60.where(buy["adx_m15"] >= 0.25, 0),
        "R8 rev15+adx<.20": (-sig15).where(buy["adx_m15"] < 0.20, 0),
        "R9 cusum1 cont": cus[1.0].reindex(buy.index).fillna(0),
        "R10 cusum1 rev": -cus[1.0].reindex(buy.index).fillna(0),
        "R11 cusum2 cont": cus[2.0].reindex(buy.index).fillna(0),
        "R12 cusum2 rev": -cus[2.0].reindex(buy.index).fillna(0),
    }
    res, yearly = {}, {}
    for name, s in rules.items():
        s = s[s != 0].astype(int)
        tr = pd.DataFrame({"g": s.index.to_numpy(), "side": s.to_numpy()}).merge(dd, on=["g", "side"])
        res[name] = daily_metrics(tr, days, gold_day)
        yearly[name] = tr.groupby(pd.DatetimeIndex(tr["t_dec"]).year)["r_net"].mean()
    res = pd.DataFrame(res).T
    tested = [n for n in res.index if not n.startswith(("R1 ", "R2 ", "R3 "))]
    res["p_holm"] = np.nan
    res.loc[tested, "p_holm"] = holm(res.loc[tested, "p_one_sided"].astype(float))

    # 3.3 sampling schemes
    samp = {}
    pos = dec.set_index("g")["j"]
    for name, sel in (("grid M5", buy.index), ("cusum h=1", cus[1.0][cus[1.0] != 0].index),
                      ("cusum h=2", cus[2.0][cus[2.0] != 0].index)):
        sel = pd.Index(sel).intersection(buy.index)
        j = pos.reindex(sel).to_numpy()
        conc = np.zeros(len(b) + H + 2)
        np.add.at(conc, j, 1)
        np.add.at(conc, j + H, -1)
        conc = np.cumsum(conc)
        uniq = np.mean([np.mean(1 / conc[a:a + H]) for a in j])
        sub = dd[dd["g"].isin(sel)]
        ic = monthly_ic(sub, "r_gross")[stable] if stable else pd.DataFrame()
        samp[name] = {"decisions/day": len(sel) / len(days), "uniqueness": uniq,
                      "months_used": len(ic), "mean|IC| stable": ic.mean().abs().mean() if stable else np.nan}
    samp = pd.DataFrame(samp).T
    base = samp.loc["grid M5", "mean|IC| stable"]
    samp["add_to_E2"] = [(r["mean|IC| stable"] >= 1.25 * base) and r["decisions/day"] >= 10 if n != "grid M5" else None
                         for n, r in samp.iterrows()]

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 250)
        print(f"E1 part 2 -- rules and sampling. DEV only. H={H} m=1.5. plan sha {plan_sha[:12]}. days={len(days)}")
        print("note: CUSUM sums are reset at each trading-day boundary (the overnight break is not counted as a move).")
        print("\n[3.1-3.2] rules (R per trade; daily R = sum of trades opened that day; p = one-sided t on daily net mean)")
        print(res.astype(float).round(4).to_string())
        print("\nmean r_net per trade by year")
        print(pd.DataFrame(yearly).T.round(4).to_string())
        print(f"\n[3.3] sampling schemes (stable features from part 1: {len(stable)})")
        print(samp.to_string())
        print(f"\nseconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "e1_part2.txt").write_text(text, encoding="utf-8")
    sig_rules = [n for n in tested if res.loc[n, "p_holm"] < 0.05]
    log_run("E1_part2", "ok", plan=plan_sha[:12], significant_rules=sig_rules)
    print(text)


if __name__ == "__main__":
    main()
