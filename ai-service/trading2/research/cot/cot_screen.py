"""COT screen for gold. Plan: COT_PLAN.md (frozen, sha in COT_PLAN.sha256). Descriptive, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/cot/cot_screen.py
Gold bars are cut at 2026-11-05 22:00 UTC (nothing after the HOLDOUT is read). Judged: 2016-23 and 2024..2026-06.
Horizon h = close of the h-th trading day counting the entry day as day 1.
"""
from __future__ import annotations

import hashlib
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from tsr.data import load_bars

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
COT = "D:/trading_senior/research_v3/datasets/point_in_time/cot_gold_disagg.parquet"
END = pd.Timestamp("2026-11-05 22:00", tz="UTC")
PER = {"OLD 2016-23": ("2016-01-01", "2024-01-01"), "RECENT 2024-26H1": ("2024-01-01", "2026-07-01")}
INFO = {"HOLDOUT (info)": ("2026-07-01", "2026-11-06")}
HOR = (5, 20)
SIGS = ["S1", "S2", "S3", "S4"]
NPL, SEED, MINSHIFT = 1000, 20261209, 26
COST_USD = 0.23            # spread + buffer + commission per oz, round trip (Raw ~15 pts + 2 buffer + $7/lot)
SWAP_LONG, SWAP_SHORT = -0.063, 0.016   # per year, on price


def signals(c):
    c = c.sort_values("publication_time").reset_index(drop=True)
    x = c.mm_net_oi
    comm = (c.pm_long + c.sw_long - c.pm_short - c.sw_short) / c.oi
    past = x.shift(1).rolling(156, min_periods=156)
    return pd.DataFrame({"pub": c.publication_time, "S1": x.diff(1), "S2": x - x.shift(4),
                         "S3": (x - past.mean()) / past.std(), "S4": comm.diff(1)})


def gold():
    b = load_bars("XAUUSD", allow_lockbox=True)
    b = b[b.index < END]
    td = (b.index.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    d = b.groupby(td).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"))
    pc = d.c.shift(1)
    tr = pd.concat([d.h - d.l, (d.h - pc).abs(), (d.l - pc).abs()], axis=1).max(axis=1)
    d["atr_prev"] = tr.rolling(20, min_periods=20).mean().shift(1)    # completed days only
    return b, td, d


def events(S, b, td, d):
    idx = b.index
    days = d.index
    rows = []
    for _, s in S.iterrows():
        i = idx.searchsorted(s.pub, side="left")
        if i + 1 >= len(idx):
            continue
        ent = idx[i + 1]; px = b.open.iat[i + 1]; d0 = td[i + 1]
        k0 = days.get_loc(d0)
        r = {"pub": s.pub, "entry": ent, "tday": d0, "px": px, "atr": d.atr_prev.iat[k0], **{g: s[g] for g in SIGS}}
        for h in HOR:
            k = k0 + h - 1
            if k < len(days) and (k < len(days) - 1 or days[k] < END.tz_convert(None)):
                r[f"exit{h}"] = days[k]; r[f"cl{h}"] = d.c.iat[k]
            else:
                r[f"exit{h}"] = pd.NaT; r[f"cl{h}"] = np.nan
        rows.append(r)
    E = pd.DataFrame(rows)
    for h in HOR:
        E[f"f{h}"] = (E[f"cl{h}"] - E.px) / E.atr
        nights = (E[f"exit{h}"] - E.tday).dt.days.clip(lower=0)
        E[f"swl{h}"] = E.px * SWAP_LONG * nights / 365 / E.atr
        E[f"sws{h}"] = E.px * SWAP_SHORT * nights / 365 / E.atr
        E[f"cost{h}"] = COST_USD / E.atr
    return E


def ic(sig, fwd):
    m = np.isfinite(sig) & np.isfinite(fwd)
    return spearmanr(sig[m], fwd[m]).statistic if m.sum() > 10 else np.nan


def trade(E, g, h):
    s = np.sign(E[g].to_numpy()); f = E[f"f{h}"].to_numpy()
    sw = np.where(s > 0, E[f"swl{h}"], E[f"sws{h}"])
    r = s * f - E[f"cost{h}"].to_numpy() + sw
    r[s == 0] = np.nan
    lg = f - E[f"cost{h}"].to_numpy() + E[f"swl{h}"].to_numpy()
    return r, lg


def main():
    h_ = hashlib.sha256(open(os.path.join(HERE, "COT_PLAN.md"), "rb").read()).hexdigest()
    assert h_ == open(os.path.join(HERE, "COT_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(OUT, exist_ok=True)
    S = signals(pd.read_parquet(COT))
    b, td, d = gold()
    S = S[(S.pub >= b.index[0]) & (S.pub < END)]
    E = events(S, b, td, d)
    E = E[np.isfinite(E.atr)].reset_index(drop=True)
    L = [f"=== COT screen {pd.Timestamp.now()}  plan {h_[:16]} (matches frozen)",
         f"weeks with gold data: {len(E)} ({E.tday.min().date()} .. {E.tday.max().date()}); entry = open of the minute after publication_time"]
    allp = {**PER, **INFO}
    pmask = {pn: ((E.tday >= a) & (E.tday < b_)).to_numpy() for pn, (a, b_) in allp.items()}
    rng = np.random.default_rng(SEED)
    n = len(E)
    shifts = rng.integers(MINSHIFT, n - MINSHIFT, NPL)
    res = []
    for g in SIGS:
        sig = E[g].to_numpy()
        for h in HOR:
            f = E[f"f{h}"].to_numpy()
            r, lg = trade(E, g, h)
            row = {"cell": f"{g} h{h}"}
            for pn, m in pmask.items():
                row[f"{pn}|IC"] = ic(sig[m], f[m])
                mm = m & np.isfinite(sig) & np.isfinite(f) & (sig != 0)
                row[f"{pn}|hit%"] = (np.sign(sig[mm]) == np.sign(f[mm])).mean() * 100 if mm.any() else np.nan
                row[f"{pn}|n"] = int(mm.sum())
                row[f"{pn}|trade"] = np.nanmean(r[mm]) if mm.any() else np.nan
                row[f"{pn}|long"] = np.nanmean(lg[mm]) if mm.any() else np.nan
                row[f"{pn}|long%"] = (sig[mm] > 0).mean() * 100 if mm.any() else np.nan
            for pn in PER:
                m = pmask[pn]
                pl = np.array([abs(ic(np.roll(sig, k)[m], f[m])) for k in shifts])
                row[f"{pn}|pl95"], row[f"{pn}|pl99"] = np.nanpercentile(pl, 95), np.nanpercentile(pl, 99)
            res.append(row)
            print(row["cell"], "done", flush=True)
    R = pd.DataFrame(res).set_index("cell")
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    for pn in allp:
        cols = [c for c in R.columns if c.startswith(pn + "|")]
        L += [f"\n--- {pn} (fwd and trade in daily-ATR units) ---", R[cols].rename(columns=lambda c: c.split("|")[1]).round(3).to_string()]
    L.append("\nsuccess rule: same IC sign both periods; |IC| > placebo 99% (OLD) and > 95% (RECENT); trade > always-long both periods")
    passed = []
    o, rc = "OLD 2016-23", "RECENT 2024-26H1"
    for c, x in R.iterrows():
        ok = (np.sign(x[f"{o}|IC"]) == np.sign(x[f"{rc}|IC"]), abs(x[f"{o}|IC"]) > x[f"{o}|pl99"],
              abs(x[f"{rc}|IC"]) > x[f"{rc}|pl95"], x[f"{o}|trade"] > x[f"{o}|long"] and x[f"{rc}|trade"] > x[f"{rc}|long"])
        L.append(f"  {c}: {''.join('P' if v else 'F' for v in ok)}  => {'PASS' if all(ok) else 'fail'}")
        if all(ok):
            passed.append(c)
    L.append(f"\n=> {'PASS: ' + ', '.join(passed) + ' -> formal trial candidate' if passed else 'no cell passes: COT / positioning topic closed'}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, "cot_result.txt"), "w", encoding="utf-8").write(txt)
    E.to_parquet(os.path.join(OUT, "cot_events.parquet"))


if __name__ == "__main__":
    main()
