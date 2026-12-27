"""DIVERSIFY-1 (research_v3/experiments/registered/DIVERSIFY-1.md): TRIAD + one existing uncorrelated engine.
usage: python scripts/diversify1.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import triad_smooth as TSM  # noqa: E402
import uni_book as UB  # noqa: E402
from tsr import btc_triad as bt  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import apply_swap, simulate  # noqa: E402
from tsr.costs import INSTRUMENTS  # noqa: E402
from tsr.data import load_bars  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/DIVERSIFY-1_results.md"


def to_tday(dates):
    """calendar date -> TRIAD trading day (Sat/Sun -> next Monday)"""
    d = pd.to_datetime(pd.Series(dates))
    d = d + pd.to_timedelta(np.where(d.dt.weekday == 5, 2, np.where(d.dt.weekday == 6, 1, 0)), unit="D")
    return d.dt.date.to_numpy()


def triad():
    T = TSM.book(); k, _ = TSM.run(T, 30)
    st = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet")
    days = pd.Index([pd.Timestamp(x).date() for x in st.index])
    return TSM.daily(T, k, days), st, days


def dirml_s3():
    import t03_dirml_triadstyle as T3
    T = T3.table()
    stored = pd.read_parquet(T3.LAB + "dirml_preds_lvl1_bag5.parquet", columns=["market", "t0", "pred"])
    S = T[["market", "t0"]].reset_index().merge(stored, on=["market", "t0"], how="inner")
    rows = S["index"][(S.pred.abs() > 3 * T.cost_r.to_numpy()[S["index"]]) & T.traded.to_numpy()[S["index"]]]
    PS = pd.DataFrame({"row": S["index"], "side": np.sign(S.pred), "s": 0.0})
    B = T3.book(T, PS[PS.row.isin(rows)])
    return B.groupby("day").R.sum()


def breakout_b():
    bars = load_bars("BTCUSD"); cost = INSTRUMENTS["BTCUSD"]["cost"]
    h = bt.h1_frame(bars); h = h[h.index < pd.Timestamp("2026-01-01", tz="UTC")]
    fam = bt.families(h)
    s = fam["S_DAYEXT7"].copy(); pw = fam["L_PW"]
    both = pd.DataFrame({"s": s.where(s != 0, pw), "d": h.index.floor("1D")})
    sig = pd.Series(0, index=h.index); nz = both[both.s != 0]; first = ~nz.duplicated(subset=["d", "s"])
    sig[nz.index[first]] = nz.s[first]
    up, dn = h.dclose > h.dema50, h.dclose < h.dema50
    sig = sig.where(((sig > 0) & up) | ((sig < 0) & dn), 0)
    idx = np.flatnonzero(sig.to_numpy() != 0); x = h.iloc[idx]
    od = pd.DataFrame({"ts": x.ts.to_numpy(), "side": sig.to_numpy()[idx].astype(int), "entry_type": "market",
                       "sl_dist": 0.5 * x.atr.to_numpy(), "tp_r": np.nan, "force_exit_ts": x.ts.to_numpy() + pd.Timedelta(hours=72)})
    t = simulate(bars, od, cost); t = t[t.filled]; t = apply_swap(t, bt.SWAP_L, bt.SWAP_S)
    keep, open_ = [], {1: [], -1: []}
    for i, r in t.sort_values("entry_time").iterrows():                 # cap 3 per side (as frozen)
        sd = int(r.side); open_[sd] = [e for e in open_[sd] if e > r.entry_time]
        if len(open_[sd]) < 3:
            open_[sd].append(r.exit_time); keep.append(i)
    t = t.loc[keep]
    print("BREAKOUT-B trades", len(t), "R/trade", round(t.r.mean(), 3), flush=True)
    return t.r.groupby(to_tday(t.exit_time.dt.tz_convert("America/New_York").dt.date)).sum()


def combine(tri, c, days):
    c = c.groupby(level=0).sum().reindex(days, fill_value=0.0)
    m = pd.Series([pd.Timestamp(d).to_period("M") for d in days], index=days)
    k = pd.Series(np.nan, index=days)
    for M in m.unique():
        prev = ((m >= M - 12) & (m < M)).to_numpy()
        if prev.sum() >= 120 and c[prev].std() > 0:
            k[(m == M).to_numpy()] = 0.5 * tri[prev].std() / c[prev].std()
    return c, k


def main():
    tri, st, days = triad()
    cands = {"DIRML-S3": (dirml_s3(), 2025), "DIRML-GOLD": (pd.Series(st.DIRML_GOLD.to_numpy(), index=days), 2026),
             "BREAKOUT-B": (breakout_b(), 2025)}
    md = ["# DIVERSIFY-1 results\n", "Spec: research_v3/experiments/registered/DIVERSIFY-1.md\n"]
    ver = []
    for nm, (cs, last) in cands.items():
        c, k = combine(tri, cs, days)
        sc = (c * k).fillna(0.0); comb = tri + sc
        rows = []
        for y in range(2020, last + 1):
            sel = np.array([d.year == y for d in days])
            a, b, cc = UB.metrics(tri[sel]), UB.metrics(comb[sel]), sc[sel]
            rows.append({"year": y, "cand R (scaled)": cc.sum(), "corr": np.corrcoef(c[sel], tri[sel])[0, 1],
                         "cand R on TRIAD losing days": cc[tri[sel] < 0].sum(), "TRIAD Sharpe": a["Sharpe"], "COMB Sharpe": b["Sharpe"],
                         "TRIAD totR": a["totR"], "COMB totR": b["totR"], "TRIAD maxDD": a["maxDD"], "COMB maxDD": b["maxDD"],
                         "TRIAD longDD": a["longest DD days"], "COMB longDD": b["longest DD days"], "TRIAD pos wk%": a["pos weeks %"],
                         "COMB pos wk%": b["pos weeks %"], "TRIAD pos d%": a["pos days %"], "COMB pos d%": b["pos days %"],
                         "TRIAD months": a["pos months"], "COMB months": b["pos months"], "TRIAD top10%": a["top10 days % of R"],
                         "COMB top10%": b["top10 days % of R"]})
        Y = pd.DataFrame(rows).set_index("year")
        selall = np.array([2020 <= d.year <= last for d in days])
        corr = np.corrcoef(c[selall], tri[selall])[0, 1]
        wins = sum((Y.loc[y, "COMB Sharpe"] > Y.loc[y, "TRIAD Sharpe"]) and
                   ((Y.loc[y, "COMB pos wk%"] > Y.loc[y, "TRIAD pos wk%"]) or (Y.loc[y, "COMB longDD"] < Y.loc[y, "TRIAD longDD"]))
                   for y in range(last - 2, last + 1))
        ok = corr <= 0.2 and c[selall].sum() > 0 and wins >= 2
        ver.append({"candidate": nm, "corr": corr, "own total R (unscaled)": c[selall].sum(), "years improved (of last 3)": wins,
                    "verdict": "RECOMMEND probation" if ok else "not recommended"})
        md += [f"## {nm}\n", Y.round(2).to_markdown(), ""]
        pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
        print(nm); print(Y.round(2).to_string(), flush=True)
    V = pd.DataFrame(ver)
    md += ["## Registered decision\n", V.round(3).to_markdown(index=False)]
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(V.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
