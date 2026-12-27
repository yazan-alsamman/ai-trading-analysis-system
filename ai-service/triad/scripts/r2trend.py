"""R2-TREND (research_v3/experiments/registered/R2-TREND.md): TREND trading only the trigger side; stage A checks.
usage: python -u scripts/r2trend.py [smoke]
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
import filter1 as F1  # noqa: E402
import triad_smooth as TSM  # noqa: E402
import triad_swarm14 as TS  # noqa: E402
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/R2-TREND_results.md"
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
TEST = ("2024", "2025", "2026")
YEARS = {str(y): (f"{y}-01", f"{y}-12") for y in range(2017, 2027)}
YEARS["2017"] = ("2017-04", "2017-12"); YEARS["2026"] = ("2026-01", "2026-11")
TWIN = {"2024": ("2024-01-01", "2024-12-31"), "2025-04..12": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-11-05")}


def train(R, mask, tag):
    f = P / f"r2trend_{tag}.npy"
    if f.exists() and not SMOKE:
        return np.load(f)
    X, y = R[intra5.FEAT], R.r.to_numpy()
    months = pd.period_range("2017-01", "2026-11", freq="M")[:2 if SMOKE else None]
    ps = []
    for seed in (0,) if SMOKE else (0, 1, 2):
        p = np.full(len(R), np.nan); t0 = time.time()
        for M in months:
            tr = mask & ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = mask & (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 2000:
                continue
            p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], np.clip(y[tr], -1.2, 4.0)).predict(X[te])
        ps.append(p); print(f"{tag} seed {seed} {time.time() - t0:.0f}s", flush=True)
    p = np.nanmean(np.vstack(ps), axis=0)
    if not SMOKE:
        np.save(f, p)
    return p


def picks(R, p, per_day=5):
    U = R[["entry_idx", "entry_time", "m", "d", "ctype", "side", "i"]].assign(r=R.r2)
    tdays = U.groupby("m").d.nunique()
    return U, F1.book(U, p, per_day, pd.Period("2017-04", "M"), tdays)


def yearly(U, B, wins):
    return {w: F1.window(U, B, lo, hi) for w, (lo, hi) in wins.items()}


def tp2_exits(B, D, cal):
    """re-simulate the picked rows with the TP2 orders of scripts/intra5_dev_tp2label.py to get their exit bars."""
    bars = D["bars"]; idx = bars.index; si = B.i.to_numpy(); ts = idx[si]
    A = pd.read_parquet(P / "intra5_rows.parquet", columns=["risk"]).risk.to_numpy()[B.index.to_numpy()]
    fe = day_end_utc(D["day"][si])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": ts, "side": B.side.to_numpy(), "entry_type": "market", "sl_dist": A, "tp_r": 2.0,
                      "time_stop_bars": 0, "force_exit_ts": fe})
    t = simulate(bars, o, COST)
    assert (t.entry_idx.to_numpy() == B.entry_idx.to_numpy()).all()
    err = np.nanmax(np.abs(t.r.to_numpy() - B.r.to_numpy()))
    print("TP2 re-sim max |r diff| vs stored label", round(float(err), 6), flush=True)
    return t.exit_idx.to_numpy()


def triad_daily(trend_df, days):
    T = pd.concat([TSM.levels_all(), trend_df, TS.swarm(7, 0.25)], ignore_index=True).dropna(subset=["e", "x", "r"])
    T = T[(T.t >= "2019-01-01") & (T.t < "2026-11-06")]
    T["e"] = T.e.astype(int); T["x"] = T.x.astype(int)
    T["pri"] = T.brain.map(TSM.PRI); T["d"] = (T.t.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    T = T.sort_values(["e", "pri"]).reset_index(drop=True)
    keep, _ = TSM.run(T, 30)
    return TSM.daily(T, keep, days)


def main():
    pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
    R = F1.trend_data()
    rng_masks = {}
    cid = R.cid.to_numpy()
    for k in range(1, 6):
        u = np.random.default_rng(1000 + k).random(cid.max() + 1) < 0.5          # one random side per candidate
        rng_masks[f"PLACEBO-{k}"] = (R.side.to_numpy() == 1) == u[cid]
    masks = {"BASE": np.ones(len(R), bool), "R2": R.with_trigger.to_numpy() == 1, "R2-OPP": R.with_trigger.to_numpy() == 0, **rng_masks}
    assert all(abs(m.mean() - 0.5) < 0.01 for k, m in masks.items() if k != "BASE")
    if SMOKE:
        p = train(R, masks["PLACEBO-1"], "PLACEBO-1"); print("smoke ok", np.isfinite(p).sum()); return
    cache = {"BASE": P / "filter1_trend_BASE.npy", "R2": P / "filter1_trend_R2.npy"}
    sc = {k: (np.load(cache[k]) if k in cache else train(R, m, k)) for k, m in masks.items()}

    res, books = {}, {}
    for k, p in sc.items():
        U, B = picks(R, p); books[k] = B; res[k] = yearly(U, B, YEARS)
    Y = pd.DataFrame([{"arm": k, "year": y, **m} for k, ws in res.items() for y, m in ws.items()])
    sh = Y.pivot(index="year", columns="arm", values="Sharpe")[list(sc)]
    mean_test = sh.loc[list(TEST)].mean()
    pl = [k for k in sc if k.startswith("PLACEBO")]
    a1 = bool((mean_test["R2"] > mean_test[pl]).all() and sum(sh.loc[y, "R2"] > sh.loc[y, "BASE"] for y in TEST) >= 2)

    bud = []
    for n in (4, 6):
        for k in ("BASE", "R2"):
            U, B = picks(R, sc[k], n)
            for y in TEST:
                bud.append({"per day": n, "arm": k, "year": y, **F1.window(U, B, *YEARS[y])})
    BU = pd.DataFrame(bud)
    a2 = all(sum(BU[(BU["per day"] == n) & (BU.arm == "R2") & (BU.year == y)].Sharpe.iloc[0] >
                 BU[(BU["per day"] == n) & (BU.arm == "BASE") & (BU.year == y)].Sharpe.iloc[0] for y in TEST) >= 2 for n in (4, 6))

    split = []
    for k in ("BASE", "R2"):
        B = books[k]; B = B[B.m >= pd.Period("2024-01", "M")]
        for col, names in (("ctype", {0: "PULLBACK", 1: "LEVEL"}), ("side", {1: "long", -1: "short"})):
            for v, nm in names.items():
                g = B[B[col] == v]
                split.append({"arm": k, "group": nm, "trades": len(g), "win %": (g.r > 0).mean() * 100, "R/trade": g.r.mean(), "totR": g.r.sum()})
    SP = pd.DataFrame(split)

    D = load(); cal = cal_mod.load_all()
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    days = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    tr_rows = []; dd = {}
    for k in ("BASE", "R2"):
        B = books[k]; B = B[B.entry_time >= "2019-01-01"]
        x = tp2_exits(B, D, cal)
        td = pd.DataFrame({"brain": "TREND", "e": B.entry_idx.to_numpy(), "x": x, "side": B.side.to_numpy(), "r": B.r.to_numpy(), "u": 0.5, "t": B.entry_time.to_numpy()})
        td["t"] = pd.to_datetime(td.t, utc=True)
        dd[k] = triad_daily(td, days)
        for w, (lo, hi) in TWIN.items():
            s = dd[k][(dd[k].index >= pd.Timestamp(lo).date()) & (dd[k].index <= pd.Timestamp(hi).date())]
            tr_rows.append({"TREND arm": k, "window": w, **UB.metrics(s)})
    TT = pd.DataFrame(tr_rows)
    b, r = TT[TT["TREND arm"] == "BASE"].set_index("window"), TT[TT["TREND arm"] == "R2"].set_index("window")
    a3 = bool(sum(r.loc[w, "Sharpe"] > b.loc[w, "Sharpe"] for w in TWIN) >= 2 and
              sum(r.loc[w, "longest DD days"] <= b.loc[w, "longest DD days"] for w in TWIN) >= 2 and
              r.totR.sum() >= 0.9 * b.totR.sum())
    ok = a1 and a2 and a3
    a3txt = ", ".join("%s %.2f vs %.2f" % (w, r.loc[w, "Sharpe"], b.loc[w, "Sharpe"]) for w in TWIN)
    ver = (f"- A1 placebo: R2 mean test Sharpe {mean_test['R2']:.2f}; placebos {', '.join(f'{mean_test[k]:.2f}' for k in pl)}; "
           f"BASE {mean_test['BASE']:.2f}; R2-OPP {mean_test['R2-OPP']:.2f} -> {'pass' if a1 else 'FAIL'}\n"
           f"- A2 budget 4 and 6 per day -> {'pass' if a2 else 'FAIL'}\n"
           f"- A3 TRIAD level: Sharpe {a3txt}; "
           f"total R {r.totR.sum():.0f} vs {b.totR.sum():.0f} -> {'pass' if a3 else 'FAIL'}\n"
           f"\n**Stage A: {'PASS -> stage B forward shadow' if ok else 'FAIL'}**")
    cols = ["arm", "year", "/day", "win %", "R/trade", "totR", "Sharpe", "maxDD", "longest DD days", "pos months"]
    md = ["# R2-TREND results\n", "Spec: research_v3/experiments/registered/R2-TREND.md\n",
          "## Daily Sharpe by year and arm\n", sh.round(2).to_markdown(), "\n## All arms by year\n", Y[cols].round(2).to_markdown(index=False),
          "\n## Budget check\n", BU.drop(columns=["top10 days % of R"]).round(2).to_markdown(index=False),
          "\n## 2024-26 by candidate type and side\n", SP.round(3).to_markdown(index=False),
          "\n## TRIAD level (cap 30, v1.2 R units)\n", TT.round(2).to_markdown(index=False), "\n## Registered decision\n", ver]
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(sh.round(2).to_string()); print(BU[["per day", "arm", "year", "win %", "totR", "Sharpe"]].round(2).to_string(index=False))
    print(SP.round(3).to_string(index=False)); print(TT.round(2).to_string(index=False)); print(ver)


if __name__ == "__main__":
    main()
