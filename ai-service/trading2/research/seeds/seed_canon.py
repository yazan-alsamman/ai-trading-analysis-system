"""Ten seeds on the canonical LEVELS version. Note: SEED_CANON_NOTE.md (frozen). Descriptive. No HOLDOUT.
    D:/trading_senior/.venv/Scripts/python.exe research/seeds/seed_canon.py
Old (trial-11 order) seed books are rebuilt from out/seed_scores.parquet (saved by seed_check.py).
"""
from __future__ import annotations

import hashlib
import itertools
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "common")); sys.path.insert(0, os.path.join(HERE, "..", "trials"))
import run_t11 as T11  # noqa: E402
from canon import canonical  # noqa: E402
from run_t4 import COST, CUT, book, trading_day  # noqa: E402
from seed_check import SEEDS, keys, score  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import build_trades  # noqa: E402

PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01"), "2022-26/6 (planning)": ("2022-01-01", "2026-07-01")}
RES = os.path.join(HERE, "out")


def pstats(d, days):
    out = {}
    for pn, (a, b) in PER.items():
        z = d[(d.entry_time >= a) & (d.entry_time < b)]
        dd = days[(days >= pd.Timestamp(a)) & (days < pd.Timestamp(b))]
        daily = z.groupby(trading_day(z.entry_time)).pnl.sum().reindex(dd, fill_value=0.0)
        eq = z.pnl.cumsum().to_numpy()
        yrs = len(dd) / 252 if len(dd) else np.nan
        out[pn] = {"n": len(z), "meanR": z.r.mean(), "total_R": z.pnl.sum(), "R_per_year": z.pnl.sum() / yrs,
                   "trades_per_day": len(z) / len(dd), "sharpe": daily.mean() / daily.std() * np.sqrt(252),
                   "max_dd": float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(z) else 0.0}
    return out


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "SEED_CANON_NOTE.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "SEED_CANON_NOTE.sha256")).read().split()[0], "note changed"
    t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < CUT]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    traw, _ = build_trades(bars, cal, COST, 25.0)
    t, X = canonical(traw, _)
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L = [f"=== seeds on canonical version {pd.Timestamp.now()}  note {h[:16]} (matches frozen); data to {bars.index[-1]} (no HOLDOUT)"]
    OS = pd.read_parquet(os.path.join(RES, "seed_scores.parquet"))
    assert (OS.entry_time.to_numpy() == traw.entry_time.to_numpy()).all()
    P, B, Bo = {}, {}, {}
    for sd in [None] + SEEDS:
        p = score(t, X, sd); w = T11.weights(t, p); P[sd], B[sd] = p, book(t, p, w, bars)
        po = OS[f"p_{'default' if sd is None else sd}"].to_numpy(); Bo[sd] = book(traw, po, T11.weights(traw, po), bars)
        print("seed", sd, "done", f"{time.time()-t0:.0f}s", flush=True)
    ref = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet"))
    ref = ref[ref.entry_time < CUT]
    ok = len(ref) == len(B[None]) and np.allclose(ref.pnl.to_numpy(), B[None].pnl.to_numpy())
    L.append(f"REPRO default seed vs canonical book: {len(B[None])} vs {len(ref)} -> {'OK' if ok else 'MISMATCH'}"); assert ok
    pm = np.nanmean(np.vstack([P[s] for s in SEEDS]), axis=0)
    Bm = book(t, pm, T11.weights(t, pm), bars)
    new = {s: pstats(B[s], days) for s in [None] + SEEDS}; old = {s: pstats(Bo[s], days) for s in [None] + SEEDS}
    rows = {**{("default" if s is None else f"seed{s}"): new[s] for s in [None] + SEEDS}, "MEAN of 10 (bagged)": pstats(Bm, days)}
    ST = pd.DataFrame({(k, pn): v for k, d in rows.items() for pn, v in d.items()}).T
    L += ["\n--- canonical version, per seed (book after cap 3)", ST.round(3).to_string(), ""]
    verdict = {}
    for pn in PER:
        nt = np.array([new[s][pn]["total_R"] for s in SEEDS]); ot = np.array([old[s][pn]["total_R"] for s in SEEDS])
        ns = np.array([new[s][pn]["sharpe"] for s in SEEDS]); os_ = np.array([old[s][pn]["sharpe"] for s in SEEDS])
        d = nt - ot; se = d.std(ddof=1) / np.sqrt(len(d))
        L.append(f"{pn}: seed-mean total R canonical {nt.mean():.1f} (sd {nt.std(ddof=1):.1f}, {nt.std(ddof=1)/nt.mean()*100:.1f}%, range {nt.min():.1f}..{nt.max():.1f}) "
                 f"vs old {ot.mean():.1f} | paired diff {d.mean():+.1f} (SE {se:.1f}, t {d.mean()/se:+.2f}) | "
                 f"sharpe {ns.mean():.2f} vs {os_.mean():.2f} | mean R {np.mean([new[s][pn]['meanR'] for s in SEEDS]):.3f} vs {np.mean([old[s][pn]['meanR'] for s in SEEDS]):.3f} | "
                 f"R/yr {np.mean([new[s][pn]['R_per_year'] for s in SEEDS]):.1f} | max_dd mean {np.mean([new[s][pn]['max_dd'] for s in SEEDS]):.1f} worst {min(new[s][pn]['max_dd'] for s in SEEDS):.1f} | "
                 f"default canonical rank {int((nt > new[None][pn]['total_R']).sum()) + 1}/11")
        if pn != "2022-26/6 (planning)":
            verdict[pn] = "improved" if d.mean() > 2 * se else ("no difference" if abs(d.mean()) <= 2 * se else "worse")
    for pn, (a, b) in list(PER.items())[:2]:
        ks = {s: keys(B[s][(B[s].entry_time >= a) & (B[s].entry_time < b)]) for s in SEEDS}
        jj = np.array([len(ks[i] & ks[j]) / len(ks[i] | ks[j]) for i, j in itertools.combinations(SEEDS, 2)]) * 100
        L.append(f"{pn}: Jaccard seed pairs (canonical) median {np.median(jj):.1f}% [{jj.min():.1f}..{jj.max():.1f}]")
    y = t.entry_time.dt.year
    SR = pd.DataFrame({("default" if s is None else f"s{s}"): pd.Series(T11.weights(t, P[s]) > 0).groupby(y.to_numpy()).mean() * 100 for s in [None] + SEEDS})
    L += ["\n--- selection rate % (pre-cap) by year, canonical", SR.loc[2019:].round(2).to_string()]
    L.append(f"\nreading (SEED_CANON_NOTE): {verdict} -> fix {'improved the model' if all(v == 'improved' for v in verdict.values()) else ('makes no difference' if all(v == 'no difference' for v in verdict.values()) else 'mixed: record as is')}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(RES, "seed_canon_result.txt"), "w", encoding="utf-8").write(txt)
    pd.DataFrame({**{f"p_{'default' if s is None else s}": P[s] for s in [None] + SEEDS}, "p_mean": pm, "entry_time": t.entry_time,
                  "side": t.side, "r": t.r}).to_parquet(os.path.join(RES, "seed_canon_scores.parquet"))


if __name__ == "__main__":
    main()
