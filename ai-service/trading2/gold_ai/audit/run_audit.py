"""Stage-1 data audit. Writes gold_ai/reports/data_audit.txt.

Quality checks read every period with the QUALITY-AUDIT key (logged). The only outcome-like
statistic (section I, move size vs cost) is computed on DEV + VAL only.

Run from the repository root:  python -m gold_ai.audit.run_audit
"""
from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.bars import build_tf, load_m1
from ..periods import bounds, period_of
from ..registry import log_run
from ..settings import DRIVERS_ROOT, NEWS_PATH, REPORTS, TICK_M1_PATH, costs

KEY = "QUALITY-AUDIT"
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def h(title: str) -> None:
    print("\n" + "=" * 90 + f"\n{title}\n" + "=" * 90)


def sec_m1(m: pd.DataFrame) -> None:
    h("A. M1 bars (Raw account, bid) after conversion to UTC")
    idx = m.index
    print(f"rows={len(m):,}  first={idx[0]}  last={idx[-1]}")
    print(f"duplicates={idx.duplicated().sum()}  monotonic={idx.is_monotonic_increasing}  DST conversion errors=0 (server_to_utc raises)")
    bad_hi = (m.high < m[["open", "close"]].max(axis=1)).sum()
    bad_lo = (m.low > m[["open", "close"]].min(axis=1)).sum()
    print(f"OHLC violations: high<max(o,c)={bad_hi} low>min(o,c)={bad_lo} nonpositive={(m[['open','high','low','close']] <= 0).any(axis=1).sum()}")
    y = idx.year
    per = pd.DataFrame({
        "rows": m.groupby(y).size(),
        "days": m.groupby(y)["srv"].apply(lambda s: s.dt.normalize().nunique()),
        "spread0": m["spread"].eq(0).groupby(y).sum(),
        "spread_med": m.groupby(y)["spread_f"].median(),
        "spread_p99": m.groupby(y)["spread_f"].quantile(0.99),
        "spread>60": m["spread_f"].gt(60).groupby(y).sum(),
        "flat_%": (m.high.eq(m.low).groupby(y).mean() * 100).round(2),
    })
    print(per)

    gaps = idx.to_series().diff()
    g = gaps[gaps > pd.Timedelta(minutes=5)]
    srv_end = m["srv"].shift(1).reindex(g.index)
    weekend = g > pd.Timedelta(hours=40)
    daily = (~weekend) & (srv_end.dt.hour >= 22) & (g <= pd.Timedelta(hours=3))
    other = ~(weekend | daily)
    print(f"\ngaps>5min: total={len(g):,} weekend={weekend.sum()} daily-break={daily.sum()} other={other.sum()}")
    oth = g[other]
    print("other gaps by year (count, minutes median / max):")
    print(pd.DataFrame({"n": oth.groupby(oth.index.year).size(),
                        "med_min": (oth.dt.total_seconds() / 60).groupby(oth.index.year).median(),
                        "max_min": (oth.dt.total_seconds() / 60).groupby(oth.index.year).max()}))
    day_n = m.groupby(m["srv"].dt.normalize()).size()
    short = day_n[day_n < 1000]
    print(f"\nserver days={len(day_n):,}; days with <1000 minutes={len(short)} (holidays/early closes); "
          f"median minutes/day={day_n.median():.0f}")
    print("shortest 10 days:", ", ".join(f"{d.date()}:{n}" for d, n in short.nsmallest(10).items()))


def sec_session(m: pd.DataFrame) -> None:
    h("B. Session clock: first bar of each server day, in UTC and in server time")
    first = m.groupby(m["srv"].dt.normalize()).head(1)
    first = first[first.index.year >= 2022]
    month = first.index.month
    t_utc = first.index.strftime("%H:%M")
    t_srv = first["srv"].dt.strftime("%H:%M")
    tab = pd.crosstab([month], [t_srv.rename("srv")])
    print("first bar server time by month (2022+), counts:")
    print(tab)
    print("\nfirst bar UTC time, most common per month:")
    print(pd.Series(t_utc, index=month).groupby(level=0).agg(lambda s: s.value_counts().index[0]))


def sec_tf(m: pd.DataFrame) -> dict:
    h("C. Higher timeframes built from M1 (server-clock buckets)")
    exp = {"M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}
    out = {}
    rows = []
    for tf in ["M5", "M15", "M30", "H1", "H4", "D1"]:
        b = build_tf(m, tf)
        out[tf] = b
        full = exp.get(tf)
        inc = (b["n_min"] < full).mean() * 100 if full else (b["n_min"] < 1300).mean() * 100
        rows.append({"tf": tf, "bars": len(b), "incomplete_%": round(inc, 2),
                     "avail>open": bool((b["avail_utc"] > b.index).all()),
                     "sorted": bool(b["avail_utc"].is_monotonic_increasing)})
    print(pd.DataFrame(rows).to_string(index=False))
    print("(incomplete = fewer minutes than the bucket length; D1: <1300 minutes)")
    # internal consistency: H1 from M1 equals H1 aggregated from M5
    h1, m5 = out["H1"], out["M5"]
    m5s = m5.copy()
    m5s["bucket"] = m5s.index.floor("h")
    agg = m5s.groupby("bucket").agg(high=("high", "max"), low=("low", "min"))
    j = h1[["high", "low"]].join(agg, rsuffix="_m5", how="inner")
    print(f"H1 vs M5->H1 consistency: max |diff high|={np.abs(j.high - j.high_m5).max():.6f} "
          f"max |diff low|={np.abs(j.low - j.low_m5).max():.6f} (rows {len(j):,})")
    return out


def sec_ticks(m: pd.DataFrame) -> None:
    h("D. Tick-built M1 (Standard account, UTC) vs Raw M1")
    t = pd.read_parquet(TICK_M1_PATH)
    print(f"tick M1 rows={len(t):,} first={t.index[0]} last={t.index[-1]}")
    common = m.index.intersection(t.index)
    only_raw = m.index[(m.index >= t.index[0]) & (m.index <= t.index[-1])].difference(t.index)
    only_tick = t.index[t.index <= m.index[-1]].difference(m.index)
    print(f"common minutes={len(common):,}  only in Raw={len(only_raw):,}  only in ticks={len(only_tick):,}")
    d = (t.loc[common, "close"] - m.loc[common, "close"]) / 0.01
    print(f"close(tick Standard) - close(Raw), points: median={d.median():.1f} p10={d.quantile(.1):.1f} p90={d.quantile(.9):.1f}")
    rr = m["close"].diff().reindex(common)
    rt = t["close"].diff().reindex(common)
    for lag in (-1, 0, 1):
        print(f"  corr(1-min returns) lag {lag:+d}: {rr.corr(rt.shift(lag)):.3f}")
    sp = t.loc[common, ["spread_mean", "spread_max"]].sub(m.loc[common, "spread_f"], axis=0)
    print(f"Standard spread_mean - Raw bar spread: median={sp['spread_mean'].median():.1f} pts; "
          f"Standard spread_max - spread_mean median={(t['spread_max'] - t['spread_mean']).median():.1f} pts")
    print(f"tick M1 after the last Raw bar: {(t.index > m.index[-1]).sum():,} minutes "
          f"(up to {t.index[-1]}) -> part of FORWARD, not used for research")


def sec_anomalies(m: pd.DataFrame) -> None:
    h("E. Price and spread anomalies")
    rng = m.high - m.low
    med = rng.rolling(1440, min_periods=200).median()
    spike = (rng > 25 * med) & (rng > 5)
    news = pd.read_parquet(NEWS_PATH)
    ev = news[(news["currency"] == "USD") & (news["importance"] >= 3)]["time"].drop_duplicates().sort_values().to_numpy()
    st = m.index[spike].to_numpy()
    pos = np.searchsorted(ev, st)
    dist = np.full(len(st), np.inf)
    for k in (pos - 1, pos):
        ok = (k >= 0) & (k < len(ev))
        dd = np.abs((st[ok] - ev[k[ok]]) / np.timedelta64(1, "m"))
        dist[ok] = np.minimum(dist[ok], dd)
    print(f"range spikes (>25x 1-day rolling median and >$5): {spike.sum():,}; "
          f"within 5 min of a high-impact USD event: {(dist <= 5).mean() * 100:.0f}%")
    print(pd.Series(spike).groupby(m.index.year).sum().rename("spikes per year").to_string())
    jumps = (m.open - m.close.shift(1)).abs()
    contig = m.index.to_series().diff() == pd.Timedelta(minutes=1)
    print(f"open vs previous close on consecutive minutes, > $3: {(jumps[contig] > 3).sum()}")
    sp = m["spread_f"]
    print(f"spread_f > 100 pts: {(sp > 100).sum():,} minutes; max {sp.max():.0f}")


def sec_drivers(m: pd.DataFrame) -> None:
    h("F. Cross-asset M1 drivers (D:/trading_senior/data, read in place, UTC)")
    gold_min = m.index
    rows = []
    g25 = m.loc["2025-01-01":"2025-03-31", "close"].diff()
    for sym in ["DXY", "EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF", "USDSEK", "SILVER", "USSPX500", "USNDAQ100", "BITCOIN"]:
        parts = [pd.read_parquet(p) for sub in ("processed/drivers", "lockbox/drivers")
                 if (p := DRIVERS_ROOT / sub / f"{sym}_M1.parquet").exists()]
        d = pd.concat(parts)
        d = d[~d.index.duplicated(keep="last")].sort_index()
        cov = gold_min.isin(d.index).mean() * 100
        gap = d.index.to_series().diff().max()
        r = d["close"].diff().reindex(g25.index)
        rows.append({"sym": sym, "rows": len(d), "first": d.index[0].date(), "last": d.index[-1].date(),
                     "gold_min_cov_%": round(cov, 1), "max_gap_days": round(gap / pd.Timedelta(days=1), 1),
                     "corr_lag-1": round(g25.corr(r.shift(-1)), 3), "corr_lag0": round(g25.corr(r), 3),
                     "corr_lag+1": round(g25.corr(r.shift(1)), 3), "cols": ",".join(d.columns)})
    print(pd.DataFrame(rows).to_string(index=False))
    print("(corr = 1-min returns vs gold, 2025-Q1; a peak at lag 0 means the clocks agree)")
    for p in [Path("D:/trading_senior/research_v3/datasets/point_in_time/treasury_yields.parquet"),
              Path("D:/trading_senior/tmp/fred/DGS2.csv"), Path("D:/trading_senior/tmp/fred/GVZCLS.csv")]:
        if not p.exists():
            print(f"missing: {p}")
            continue
        x = pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p)
        print(f"{p.name}: rows={len(x):,} cols={list(x.columns)[:8]} first={x.iloc[0, 0]} last={x.iloc[-1, 0]}")


def sec_news() -> None:
    h("G. Economic calendar")
    n = pd.read_parquet(NEWS_PATH)
    usd = n[n["currency"] == "USD"]
    print(f"rows={len(n):,}; USD={len(usd):,}; first={n['time'].min()} last={n['time'].max()}")
    print(f"exact duplicates (event,time)={n.duplicated(['event', 'time']).sum():,}")
    y = usd["time"].dt.year
    print(pd.crosstab(y, usd["importance"]).tail(12))
    print("NOTE: 'actual' is known only after release. Features may use scheduled time, importance and "
          "'forecast'/'previous' before release; 'actual' only from the release minute.")


def sec_move_vs_cost(m: pd.DataFrame) -> None:
    h("I. Move size vs cost by horizon (DEV + VAL only; descriptive)")
    c = costs()
    _, val_end = bounds("VAL")
    x = m[m.index < val_end]
    hr = x["srv"].dt.hour
    allowed = ((hr >= 3) & (hr < 5)) | ((hr >= 8) & (hr < 22))
    grid = x.index[(x.index.minute % 5 == 4) & allowed.to_numpy()]   # M1 bars closing on M5 boundaries
    pos = x.index.get_indexer(grid)
    o = x["open"].to_numpy()
    cl = x["close"].to_numpy()
    tm = x.index.to_numpy()
    cost = ((x["spread_f"].to_numpy() + c["safety_pts"]) * c["point"] + c["commission_lot_rt"] / c["contract_oz"])
    per = period_of(grid).to_numpy()
    rows = []
    for H in (5, 15, 30, 60, 120):
        e = pos + 1
        f = pos + H
        ok = f < len(x)
        e, f, p, g = e[ok], f[ok], per[ok], grid[ok]
        contiguous = (tm[f] - tm[e]) == np.timedelta64(H - 1, "m")
        mv = np.abs(cl[f] - o[e])[contiguous]
        cc = cost[e][contiguous]
        yrs = g[contiguous].year
        df = pd.DataFrame({"year": yrs, "move": mv, "cost": cc})
        t = df.groupby("year").agg(med_move=("move", "median"), med_cost=("cost", "median"))
        t["cost_%_move"] = (t.med_cost / t.med_move * 100).round(1)
        t["H"] = H
        rows.append(t.reset_index())
    out = pd.concat(rows).pivot(index="year", columns="H", values="cost_%_move")
    print("median round-trip cost as % of median |move| over H minutes (decision grid: M5 closes, allowed hours):")
    print(out)
    mv = pd.concat(rows).pivot(index="year", columns="H", values="med_move").round(2)
    print("\nmedian |move| in USD:")
    print(mv)


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    log_run("STAGE1_DATA_AUDIT", "started")
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            m = load_m1(through="ALL", key=KEY, purpose="stage-1 data quality audit")
            sec_m1(m)
            sec_session(m)
            sec_tf(m)
            sec_ticks(m)
            sec_anomalies(m)
            sec_drivers(m)
            sec_news()
            sec_move_vs_cost(m)
    except Exception as exc:
        log_run("STAGE1_DATA_AUDIT", "failed", error=repr(exc))
        sys.stdout.write(buf.getvalue())
        raise
    out = REPORTS / "data_audit.txt"
    out.write_text(buf.getvalue(), encoding="utf-8")
    log_run("STAGE1_DATA_AUDIT", "ok", output=str(out.relative_to(REPORTS.parent.parent)))
    sys.stdout.write(buf.getvalue())


if __name__ == "__main__":
    main()
