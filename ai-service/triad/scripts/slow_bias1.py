"""SLOW-BIAS-1 (research_v3/experiments/registered/SLOW-BIAS-1.md): slow daily/weekly events as a side filter on TRIAD.
usage: python -u scripts/slow_bias1.py [smoke]
"""
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import triad_smooth as TSM  # noqa: E402
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.levels import build_levels  # noqa: E402
from tsr.profile import day_profiles  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/SLOW-BIAS-1_results.md"
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
NPL = 5 if SMOKE else 100
WIN = {"DEV 2019-23": ("2019-01-01", "2023-12-31"), "2024": ("2024-01-01", "2024-12-31"),
       "2025": ("2025-01-01", "2025-12-31"), "2026": ("2026-01-01", "2026-11-05")}
TEST = ("2024", "2025", "2026")


def ffill_in(pos, group):
    s = pd.Series(np.where(pos != 0, pos, np.nan))
    return s.groupby(np.asarray(group)).ffill().fillna(0.0).to_numpy()


def signals(bars):
    f = P / "slow_bias1_signals.parquet"
    if f.exists() and not SMOKE:
        return pd.read_parquet(f)
    lv = build_levels(bars, 25.0)
    day, week = lv["day"].to_numpy(), lv["week"].to_numpy()
    c = bars.close.to_numpy()
    pdh, pdl, pwh, pwl = (lv[k].to_numpy() for k in ("pdh", "pdl", "pwh", "pwl"))
    with np.errstate(invalid="ignore"):
        pd_pos = np.where(c > pdh, 1, np.where(c < pdl, -1, 0))
        pw_pos = np.where(c > pwh, 1, np.where(c < pwl, -1, 0))
    g = bars.groupby(day)
    D = pd.DataFrame({"h": g.high.max(), "l": g.low.min()}); D["rng"] = D.h - D.l
    D["nr7"] = D.rng == D.rng.rolling(7).min()
    prev_nr7 = (D.nr7.shift(1) == True).reindex(day).to_numpy()  # noqa: E712
    nr7_pos = np.where(prev_nr7, pd_pos, 0)
    # VP-ACC: P3 composite, 3 consecutive M30 closes outside value, same day
    prof = day_profiles(bars, day, 3)
    idx = bars.index
    m30 = bars.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
    li = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
    ok = (li > 0) & (li < len(bars) - 2); m30, li = m30[ok], li[ok]
    d30, c30 = day[li], m30.close.to_numpy()
    vah = np.array([prof[d]["vah"] if d in prof else np.nan for d in d30])
    val = np.array([prof[d]["val"] if d in prof else np.nan for d in d30])
    pos = np.select([c30 > vah, c30 < val], [1, -1], 0)
    run = pos != 0
    for j in (1, 2):
        run &= np.r_[[False] * j, (pos[j:] == pos[:-j]) & (d30[j:] == d30[:-j])]
    vp_pos = np.zeros(len(bars)); vp_pos[li[run]] = pos[run]
    S = pd.DataFrame({"S1 NR7": ffill_in(nr7_pos, day), "S2 VP-ACC": ffill_in(vp_pos, day),
                      "S3 PD": ffill_in(pd_pos, day), "S4 PW": ffill_in(pw_pos, week)})
    S["day_key"] = pd.factorize(day)[0]; S["week_key"] = pd.factorize(week)[0]
    if not SMOKE:
        S.to_parquet(f)
    return S


def evaluate(T, keep_mask, days):
    """re-cap after the filter, then per-window metrics."""
    Tf = T[keep_mask].reset_index(drop=True)
    k, _ = TSM.run(Tf, 30)
    d = TSM.daily(Tf, k, days)
    out = {}
    for w, (lo, hi) in WIN.items():
        lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
        g = Tf[k & (Tf.d >= lo_).to_numpy() & (Tf.d <= hi_).to_numpy()]
        out[w] = {"trades": len(g), "win %": (g.r > 0).mean() * 100, **UB.metrics(d[(d.index >= lo_) & (d.index <= hi_)])}
    return out


def main():
    pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
    bars = load()["bars"]
    T = TSM.book()
    if SMOKE:
        T = T[T.t >= "2025-06-01"].reset_index(drop=True)
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    days = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    t0 = time.time(); S = signals(bars); print(f"signals {time.time() - t0:.0f}s", flush=True)
    b = T.e.to_numpy() - 1
    sig = [c for c in S.columns if c.startswith("S")]
    for s in sig:
        T[s] = S[s].to_numpy()[b]
    print("active share of trades:", {s: round((T[s] != 0).mean(), 3) for s in sig}, flush=True)

    # agree / against / none
    split = []
    for s in sig:
        rel = np.sign(T[s] * T.side)
        for w, (lo, hi) in WIN.items():
            m = ((T.d >= pd.Timestamp(lo).date()) & (T.d <= pd.Timestamp(hi).date())).to_numpy()
            for br in ("LEVELS", "TREND", "SWARM", "ALL"):
                mb = m & ((T.brain == br).to_numpy() if br != "ALL" else True)
                for nm, v in (("agree", 1), ("against", -1), ("none", 0)):
                    g = T[mb & (rel == v).to_numpy()]
                    if len(g):
                        split.append({"signal": s, "window": w, "brain": br, "group": nm, "trades": len(g),
                                      "win %": (g.r > 0).mean() * 100, "R/trade": g.r.mean(), "R*u": (g.r * g.u).sum()})
    SP = pd.DataFrame(split)

    t0 = time.time(); res = {"BASE": evaluate(T, np.ones(len(T), bool), days)}; print(f"one run {time.time() - t0:.1f}s", flush=True)
    for s in sig:
        res[s] = evaluate(T, (T[s] * T.side >= 0).to_numpy(), days)
    rng = np.random.default_rng(20261211)
    pl = {}
    for s in sig:
        key = S["week_key" if s == "S4 PW" else "day_key"].to_numpy()[b]
        vals = []
        for _ in range(NPL):
            flip = rng.choice([-1.0, 1.0], key.max() + 1)
            r_ = evaluate(T, (T[s] * flip[key] * T.side >= 0).to_numpy(), days)
            vals.append(np.mean([r_[y]["Sharpe"] for y in TEST]))
        pl[s] = np.array(vals); print(s, "placebo done", flush=True)

    rows, ver, passing = [], [], []
    for nm, ws in res.items():
        for w, m in ws.items():
            rows.append({"variant": nm, "window": w, **m})
    R = pd.DataFrame(rows)
    B = res["BASE"]
    for s in sig:
        x = res[s]
        c1 = x["DEV 2019-23"]["Sharpe"] > B["DEV 2019-23"]["Sharpe"]
        n2 = sum(x[y]["Sharpe"] > B[y]["Sharpe"] and x[y]["win %"] > B[y]["win %"] for y in TEST)
        mt = np.mean([x[y]["Sharpe"] for y in TEST]); q95 = np.quantile(pl[s], 0.95)
        ok = c1 and n2 >= 2 and mt > q95
        passing += [s] if ok else []
        ver.append({"signal": s, "1 DEV Sharpe up": c1, "2 test years Sharpe+win up": f"{n2}/3", "mean test Sharpe": mt,
                    "BASE mean test Sharpe": np.mean([B[y]["Sharpe"] for y in TEST]), "placebo q95": q95,
                    "placebo median": np.median(pl[s]), "verdict": "RECOMMEND forward shadow" if ok else "not recommended"})
    V = pd.DataFrame(ver)
    if passing:
        km = np.ones(len(T), bool)
        for s in passing:
            km &= (T[s] * T.side >= 0).to_numpy()
        for w, m in evaluate(T, km, days).items():
            R = pd.concat([R, pd.DataFrame([{"variant": "COMBO (info)", "window": w, **m}])], ignore_index=True)
    md = ["# SLOW-BIAS-1 results\n", "Spec: research_v3/experiments/registered/SLOW-BIAS-1.md\n",
          "## Share of TRIAD trades with an active signal\n", pd.Series({s: (T[s] != 0).mean() for s in sig}).round(3).to_frame("share").to_markdown(),
          "\n## Agree / against / no signal (R in each brain's own units; R*u = weighted sum)\n", SP.round(3).to_markdown(index=False),
          "\n## Book: BASE vs filters (cap 30 re-applied)\n", R.round(2).to_markdown(index=False),
          "\n## Registered decision\n", V.round(3).to_markdown(index=False)]
    if not SMOKE:
        OUT.write_text("\n".join(md), encoding="utf-8")
    cols = ["variant", "window", "trades", "win %", "totR", "Sharpe", "maxDD", "longest DD days", "pos days %", "pos months", "top10 days % of R"]
    a = SP[(SP.brain == "ALL")].pivot_table(index=["signal", "window"], columns="group", values=["R/trade", "trades"]).round(3)
    print(a.to_string()); print(R[cols].round(2).to_string(index=False)); print(V.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
