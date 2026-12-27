"""Trial 3: tick-level stop-and-reverse bot. Rules and pass/fail: research/trials/T3_PREREG.md (frozen).

Usage: python research/trials/run_t3.py [--days N]   (N: only the first N days, for timing)
Writes research/trials/out/t3_*.parquet / .csv and t3_result.txt; appends the trial registry.
"""
from __future__ import annotations

import glob
import hashlib
import os
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "research"))
sys.path.insert(0, os.path.join(ROOT, "research", "trials"))
from engine.config import NEWS_WINDOWS, PERIODS, SERVER_TZ  # noqa: E402
from tick_sar import pnl, sar  # noqa: E402

OUT = os.path.join(ROOT, "research/trials/out")
DS = [0.5, 1.0, 2.0, 3.0, 4.0]
MARKUP, MIN_SPREAD, COMM = 0.19, 0.05, 0.07
S_START, S_END = 1 * 60 + 5, 22 * 60 + 45
N_PLACEBO = 50
NEWS = None


def load_day(path: str):
    t = pd.read_parquet(path, columns=["bid", "ask"])
    t.index = t.index.tz_convert(SERVER_TZ).tz_localize(None)
    t = t[(t["ask"] > t["bid"])]
    ch = (t["bid"].diff() != 0) | (t["ask"].diff() != 0)
    t = t[ch.to_numpy()]
    mod = t.index.hour * 60 + t.index.minute
    day = pd.Timestamp(os.path.basename(path)[:10])
    t = t[(t.index.normalize() == day) & (mod >= S_START) & (mod < S_END)]
    mid = ((t["bid"] + t["ask"]) / 2).to_numpy()
    rs = np.maximum((t["ask"] - t["bid"]).to_numpy() - MARKUP, MIN_SPREAD)
    return day, t.index, mid, rs


def segments(day, idx):
    """[a, b) index ranges outside category-A news blocks (secondary run)."""
    blocked = np.zeros(len(idx), bool)
    ev = NEWS[(NEWS["t"] >= day - pd.Timedelta(hours=4)) & (NEWS["t"] < day + pd.Timedelta(days=1))]
    for t, name in ev[["t", "event"]].itertuples(index=False):
        post = NEWS_WINDOWS.get(name, (15, 20))[1]
        blocked |= (idx >= t - pd.Timedelta(minutes=15)) & (idx <= t + pd.Timedelta(minutes=post))
    out, a = [], None
    for i, b in enumerate(blocked):
        if not b and a is None:
            a = i
        if b and a is not None:
            out.append((a, i))
            a = None
    if a is not None:
        out.append((a, len(idx)))
    return out


def run_cfg(mid, rs, d, comm=COMM, slip=0.0, spread_mult=1.0, segs=None):
    h = rs * spread_mult / 2
    bid, ask = mid - h, mid + h
    res = []
    for a, b in (segs or [(0, len(mid))]):
        if b - a > 1:
            res.append(pnl(sar(bid[a:b], ask[a:b], d), comm, slip))
    return np.concatenate(res) if res else np.zeros(0)


def worker(path: str) -> dict:
    day, idx, mid, rs = load_day(path)
    out = {"day": day, "n_ticks": len(mid), "trades": [], "plc": []}
    if len(mid) < 1000:
        return out
    minute = idx.floor("min").asi8
    _, starts = np.unique(minute, return_index=True)
    blocks = np.split(np.arange(len(mid)), starts[1:])
    dm = np.diff(mid, prepend=mid[0])
    segs = segments(day, idx)
    for d in DS:
        R = d + COMM
        base = run_cfg(mid, rs, d)
        stress = run_cfg(mid, rs, d, comm=2 * COMM, slip=0.05, spread_mult=2.0)
        gross = run_cfg(mid, np.zeros_like(rs), d, comm=0.0)
        news = run_cfg(mid, rs, d, segs=segs)
        for kind, arr in (("base", base), ("stress", stress), ("gross", gross), ("news", news)):
            out["trades"].append((d, kind, len(arr), arr.sum() / R, (arr > 0).sum(), arr[arr > 0].sum() / R,
                                  -arr[arr < 0].sum() / R))
    rng = np.random.default_rng(abs(hash(str(day.date()))) % (2**32))
    for rep in range(N_PLACEBO):
        perm = rng.permutation(len(blocks))
        order = np.concatenate([blocks[k] for k in perm])
        m2 = mid[0] + np.cumsum(dm[order]) - dm[order][0]
        r2 = rs[order]
        for d in DS:
            arr = run_cfg(m2, r2, d)
            out["plc"].append((rep, d, len(arr), arr.sum() / (d + COMM)))
    return out


def init():
    global NEWS
    from engine.data import news_events
    n = news_events()
    NEWS = n[n["cat"] == "A"].reset_index(drop=True)


def stats(g: pd.DataFrame) -> dict:
    """g: one row per day (n, sumR, nwin, winR, lossR)."""
    n = g["n"].sum()
    daily = g.set_index("day")["sumR"]
    k = int(np.ceil(0.1 * len(daily)))
    months = daily.groupby(pd.DatetimeIndex(daily.index).to_period("M")).sum()
    return {"n": int(n), "days": len(daily), "per_day": n / len(daily), "exp_r": g["sumR"].sum() / n,
            "win%": g["nwin"].sum() / n * 100, "pf": g["winR"].sum() / max(g["lossR"].sum(), 1e-9),
            "t_day": daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily))),
            "pos_days%": (daily > 0).mean() * 100,
            "R_wo_top10%": daily.sort_values(ascending=False).iloc[k:].sum(), "total_R": daily.sum(),
            "pos_months%": (months > 0).mean() * 100}


def main():
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.sha256(open(os.path.join(ROOT, "research/trials/T3_PREREG.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(ROOT, "research/trials/T3_PREREG.sha256")).read().split()[0], "prereg changed"
    end = str(PERIODS["RECENT"][1].date())
    files = [f for f in sorted(glob.glob(os.path.join(ROOT, "GOLD/*.parquet"))) if os.path.basename(f)[:10] <= end]
    limit = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else None
    if limit:
        files = files[:limit]
    t0 = time.time()
    lines = [f"=== Trial 3 run {pd.Timestamp.now()}  prereg {h[:16]} (matches frozen); days {len(files)}"]
    with Pool(6, initializer=init) as pool:
        res = []
        for k, r in enumerate(pool.imap_unordered(worker, files, chunksize=2)):
            res.append(r)
            if (k + 1) % 50 == 0:
                print(f"  {k+1}/{len(files)} days ({time.time()-t0:.0f}s)", flush=True)
    if limit:
        print(f"timing only: {len(files)} days in {time.time()-t0:.0f}s")
        return
    T = pd.DataFrame([(r["day"],) + x for r in res for x in r["trades"]],
                     columns=["day", "d", "kind", "n", "sumR", "nwin", "winR", "lossR"]).sort_values("day")
    P = pd.DataFrame([(r["day"],) + x for r in res for x in r["plc"]], columns=["day", "rep", "d", "n", "sumR"])
    T.to_parquet(f"{OUT}/t3_days.parquet")
    P.to_parquet(f"{OUT}/t3_placebo_days.parquet")
    tab = {}
    for (d, kind), g in T.groupby(["d", "kind"]):
        tab[(d, kind)] = stats(g[g["n"] > 0])
    S = pd.DataFrame(tab).T
    lines.append(S.round(3).to_string())
    pl = P.groupby(["d", "rep"]).agg(n=("n", "sum"), sumR=("sumR", "sum"))
    pl["exp"] = pl["sumR"] / pl["n"]
    lines.append("\nplacebo (minute blocks permuted inside each day), mean R per trade over 50 runs:")
    verdicts = {}
    for d in DS:
        x = pl.loc[d, "exp"].to_numpy()
        s, s2 = tab[(d, "base")], tab[(d, "stress")]
        crit = {
            "1 exp>=0.10 & PF>=1.3 & n>=200": s["exp_r"] >= 0.10 and s["pf"] >= 1.3 and s["n"] >= 200,
            "2 day t>=2": s["t_day"] >= 2.0,
            "3 > placebo max (p99 of 50)": s["exp_r"] > x.max(),
            "4 stress exp>0": s2["exp_r"] > 0,
            "5 stability": s["pos_days%"] >= 55 and s["R_wo_top10%"] > 0 and s["pos_months%"] >= 70,
        }
        verdicts[d] = all(crit.values())
        lines.append(f"  d={d:<4} placebo median {np.median(x):+.4f} max {x.max():+.4f} | actual {s['exp_r']:+.4f} "
                     f"| gross {tab[(d, 'gross')]['exp_r']:+.4f} | " +
                     " ".join(f"[{'P' if v else 'F'}] {k[:1]}" for k, v in crit.items()) +
                     f" => {'PASS' if verdicts[d] else 'FAIL'}")
    verdict = "PASS" if any(verdicts.values()) else "FAIL"
    lines.append(f"\n=== VERDICT trial 3: {verdict}   (total {time.time()-t0:.0f}s)")
    reg = os.path.join(ROOT, "research/design/controls/out/trials.csv")
    best = max(DS, key=lambda d: tab[(d, "base")]["exp_r"])
    pd.DataFrame([{"trial": 3, "date": str(pd.Timestamp.now()), "generator": "tick SAR bot", "geometry": "d=0.5..4 $",
                   "features": "none", "model": "rule", "coverage": round(tab[(best, "base")]["per_day"], 1),
                   "delta": tab[(best, "base")]["exp_r"], "verdict": verdict}]).to_csv(
        reg, mode="a", header=not os.path.exists(reg), index=False)
    txt = "\n".join(lines)
    print(txt)
    open(f"{OUT}/t3_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
