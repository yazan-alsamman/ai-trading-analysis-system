"""Descriptive screen (NOT a trial) of the five other-market mechanisms for P3. Spec: research/cands/P3_SCREEN_SPEC.md.

Run:  D:/trading_senior/.venv/Scripts/python.exe research/cands/screen_p3.py
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from screen_candidates import OUT, ZERO, reject_events, summarize  # noqa: E402
from screen_new_families import _cool, fam_usdlead, overlap  # noqa: E402
from run_t4 import COST, CUT, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

START = pd.Timestamp("2017-01-01", tz="UTC")
RECENT0 = pd.Timestamp("2024-01-01", tz="UTC")
P = "D:/trading_senior/data/processed/"


def drv(name, idx):
    d = pd.concat([pd.read_parquet(config.PROCESSED / "drivers" / f"{name}_M1.parquet"),
                   pd.read_parquet(config.LOCKBOX_DIR / "drivers" / f"{name}_M1.parquet")])
    d = d[~d.index.duplicated()].sort_index()
    d = d[d.index < CUT]
    return d.close.reindex(idx).ffill(limit=2)


def z5(x):
    v = np.log(x); c = (v - v.shift(5)).to_numpy()
    return c, c / pd.Series(c).rolling(2000, min_periods=500).std().shift(1).to_numpy()


def lead(b, zx, gz, sign, name):
    with np.errstate(invalid="ignore"):
        m = b["okm"] & (np.abs(zx) >= 2) & (np.abs(gz) <= 0.5)
    i = np.flatnonzero(m)
    s = (sign * np.sign(zx[i])).astype(int)
    return pd.DataFrame(_cool(i, s, 30), columns=["i", "trig"]).assign(family=name)


def fam_usdlevel(bars, b, dxy):
    day = pd.Series(b["day"], index=bars.index)
    d = pd.DataFrame({"c": dxy.to_numpy(), "day": day.to_numpy()})
    g = d.groupby("day").c.agg(["max", "min"])
    prev = g.shift(1)
    hi = d.day.map(prev["max"]).to_numpy(); lo = d.day.map(prev["min"]).to_numpy()
    c = d.c.to_numpy(); out = []
    with np.errstate(invalid="ignore"):
        for mask, gold_side in ((b["okm"] & (c > hi), -1), (b["okm"] & (c < lo), 1)):
            ii = np.flatnonzero(mask)
            if len(ii):
                first = pd.Series(ii).groupby(d.day.to_numpy()[ii]).first().to_numpy()
                out += [(i, gold_side) for i in first]
    return pd.DataFrame(out, columns=["i", "trig"]).assign(family="A2 USDLEVEL")


def orders(bars, b, cal, F):
    idx = bars.index; i = F.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    fe = day_end_utc(b["day"][i])
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(sig_close)))
    veod = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    veod = pd.DatetimeIndex(veod); cap = pd.DatetimeIndex(sig_close + pd.Timedelta(hours=4))
    h4 = veod.where(np.asarray(veod <= cap), cap)        # earliest of (16:55 / news) and signal + 4 h
    base = pd.DataFrame({"ts": idx[i], "sl_dist": b["A"][i], "family": F.family.to_numpy(), "trig": F.trig.to_numpy(), "i": i})
    keep = ~blocked & (i < len(idx) - 2) & (idx[i] >= START) & np.isfinite(b["A"][i])
    rows = []
    for var, force in (("H4", h4), ("VEOD", veod)):
        for rel, mult in (("nat", 1), ("opp", -1)):
            o = base.copy(); o["force_exit_ts"] = force
            o = o[keep].reset_index(drop=True)
            o["side"], o["rel"], o["var"] = o.trig * mult, rel, var
            rows.append(o)
    return pd.concat(rows, ignore_index=True)


def others():
    sw = pd.read_parquet(P + "regime_gate_swarm_books.parquet"); sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6)]
    i5 = pd.read_parquet(P + "intra5_cd_tp2_book.parquet")
    t10 = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t10_book_main.parquet"))
    out = {}
    for n, d, c in (("SWARM", sw, "r"), ("TREND", i5, "r_tp2"), ("T10", t10, "r")):
        out[n] = pd.Series(d[c].to_numpy(), index=trading_day(pd.Series(pd.DatetimeIndex(d.entry_time)))).groupby(level=0).sum()
    return out


def main():
    t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    idx = bars.index
    _, gz = z5(bars.close)
    D = {n: drv(n, idx) for n in ("EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "USDSEK", "DXY", "SILVER", "USSPX500")}
    ch = {n: z5(D[n])[0] for n in ("EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "USDSEK")}
    basket = np.nanmean(np.vstack([-ch["EURUSD"], -ch["GBPUSD"], ch["USDJPY"], ch["USDCHF"], ch["USDCAD"], ch["USDSEK"]]), axis=0)
    bz = basket / pd.Series(basket).rolling(2000, min_periods=500).std().shift(1).to_numpy()
    fams = [fam_usdlead(bars, b),
            lead(b, bz, gz, -1, "A1 USDBASKET"),
            fam_usdlevel(bars, b, D["DXY"]),
            lead(b, z5(D["SILVER"])[1], gz, 1, "A3 SILVERLEAD"),
            lead(b, z5(D["USSPX500"])[1], gz, -1, "A4 EQSHOCK"),
            lead(b, z5(D["USDJPY"])[1], gz, -1, "A5 YENLEAD")]
    F = pd.concat(fams, ignore_index=True)[["i", "trig", "family"]]
    n_ctrl = int(F[F.family.str.startswith("A")].groupby("family").size().median())
    rng = np.random.default_rng(20261208)
    pool = np.flatnonzero(b["okm"] & np.isfinite(b["A"]))
    F = pd.concat([F, pd.DataFrame({"i": np.sort(rng.choice(pool, n_ctrl, replace=False)), "trig": rng.choice([1, -1], n_ctrl),
                                    "family": "CONTROL"})], ignore_index=True)
    print(F.family.value_counts().to_string(), f"({time.time()-t0:.0f}s)", flush=True)

    # overlaps
    F_p2 = pd.concat([intraf.families(bars, b), reject_events(bars, b)], ignore_index=True)
    ov_p2 = overlap(F, F_p2)
    ov_ul = overlap(F, F[F.family == "USDLEAD"])
    news = F[F.family.str.startswith("A")]
    ov_pair = pd.DataFrame({a: overlap(news, news[news.family == a]) for a in sorted(news.family.unique())}).round(2)

    o = orders(bars, b, cal, F)
    t = simulate(bars, o, COST); t["r0"] = simulate(bars, o, ZERO).r.to_numpy()
    t = t[t.filled].reset_index(drop=True)
    t[["family", "rel", "var", "i", "trig", "side", "entry_time", "exit_time", "reason", "r", "r0", "risk"]].to_parquet(f"{OUT}/screen_p3_trades.parquet")
    print(f"simulated {len(t):,} ({time.time()-t0:.0f}s)", flush=True)
    S = summarize(t)
    S.to_csv(f"{OUT}/screen_p3_summary.csv", index=False)

    L = [f"=== P3 screen {pd.Timestamp.now()}  (descriptive, not a trial; spec P3_SCREEN_SPEC.md)"]
    for var in ("H4", "VEOD"):
        for rel in ("nat", "opp"):
            v = S[(S["var"] == var) & (S.rel == rel)].pivot(index="family", columns="period", values=["per_day", "gross", "net", "win", "t_day"])
            L += [f"\n--- {var} side={rel} ---", v.round(3).to_string()]
    h = t[(t["var"] == "H4") & (t.rel == "nat")]
    L += ["\n--- gross R by year, H4, natural side ---", h.groupby(["family", h.entry_time.dt.year]).r0.mean().unstack().round(3).to_string()]

    O = others(); rows = []
    hr = h[h.entry_time >= RECENT0]
    ctrl_g = hr[hr.family == "CONTROL"].r0.mean()
    ny = pd.DatetimeIndex(F_i := idx[F.i.to_numpy()]).tz_convert("America/New_York").hour
    asia = pd.Series(((ny >= 18) | (ny < 3)), index=F.index).groupby(F.family.to_numpy()).mean()
    for fam, g in hr.groupby("family"):
        dd = g.groupby(trading_day(g.entry_time)).r.sum()
        cor = {}
        for n, s in O.items():
            s = s[(s.index >= pd.Timestamp("2024-01-01")) & (s.index < pd.Timestamp("2026-07-01"))]
            ii = s.index.union(dd.index)
            cor[n] = np.corrcoef(dd.reindex(ii, fill_value=0), s.reindex(ii, fill_value=0))[0, 1]
        gl, gs = g.r0[g.trig > 0].mean(), g.r0[g.trig < 0].mean()
        old = h[(h.family == fam) & (h.entry_time < RECENT0)].r0.mean()
        r = {"family": fam, "n RECENT": len(g), "gross": g.r0.mean(), "net": g.r.mean(), "win%": (g.r > 0).mean() * 100,
             "gross long sig": gl, "gross short sig": gs, "Asia% cand": asia.get(fam, np.nan) * 100,
             "corr SWARM": cor["SWARM"], "corr TREND": cor["TREND"], "corr T10": cor["T10"],
             "overlap USDLEAD": ov_ul.get(fam, np.nan), "overlap P2": ov_p2.get(fam, np.nan), "gross OLD 2017-23": old}
        c1 = r["gross"] > ctrl_g; c2 = gl >= 0 and gs >= 0; c3 = r["Asia% cand"] <= 50
        c4 = all(abs(v) < 0.20 for v in cor.values())
        r["rule 1-4"] = "".join("P" if c else "F" for c in (c1, c2, c3, c4))
        rows.append(r)
    R = pd.DataFrame(rows).set_index("family")
    ul_g = R.loc["USDLEAD", "gross"] if "USDLEAD" in R.index else np.nan
    R["copy of USDLEAD"] = (R["overlap USDLEAD"] >= 0.5) & (R.index != "USDLEAD")
    R["joins P3"] = [("ref" if f == "USDLEAD" else "no" if f == "CONTROL" else
                      ("replaces USDLEAD" if (R.loc[f, "rule 1-4"] == "PPPP" and R.loc[f, "copy of USDLEAD"] and R.loc[f, "gross"] > ul_g)
                       else "YES" if (R.loc[f, "rule 1-4"] == "PPPP" and not R.loc[f, "copy of USDLEAD"]) else "no")) for f in R.index]
    L += [f"\n=== P3 rule (RECENT, H4, natural side; CONTROL gross {ctrl_g:+.4f})", R.round(3).T.to_string(),
          "\noverlap between new families (row family's candidates near column family's, same side, +-5 bars):", ov_pair.to_string()]
    txt = "\n".join(L) + f"\n(total {time.time()-t0:.0f}s)"
    print(txt)
    open(f"{OUT}/screen_p3_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
