"""Diagnostic (not a trial): is LEVELS's top-5% selection throwing away good breaks?

Uses the walk-forward scores of trial 4 (research/trials/out/t4_all_breaks.parquet, every filled break 2018..2026H1,
scored by a model trained only on earlier years). 2019..2026H1 only (2018 = reference year).
Questions:
 Q1 R by score band (causal percentile vs all earlier-year scores), and how many days each band reaches.
 Q2 Upper bound: the best-scored break of EVERY day (hindsight inside the day) - any edge on days LEVELS skips?
 Q3 Causal one-a-day: first break of the day whose score >= q-quantile of the previous 60 trading days' scores.
 Q4 Same picks with a take-profit (approximation from mfe_r): does a TP turn the rank info into more winning days?
Writes research/levels2/out/diag_selection.txt
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
OUT = "research/levels2/out"
os.makedirs(OUT, exist_ok=True)
lines = []


def say(s=""):
    print(s)
    lines.append(str(s))


t = pd.read_parquet("research/trials/out/t4_all_breaks.parquet")
t["tday"] = (t.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.tz_localize(None).dt.normalize()
yr = t.entry_time.dt.year.to_numpy()
# causal percentile of each score vs all scores of earlier test years (2018..Y-1)
pct = np.full(len(t), np.nan)
for Y in range(2019, 2027):
    ref = np.sort(t.p_raw.to_numpy()[(yr >= 2018) & (yr < Y)])
    m = yr == Y
    pct[m] = 100 * (1 - np.searchsorted(ref, t.p_raw.to_numpy()[m], side="right") / len(ref))
t["pct"] = pct
t = t[yr >= 2019].reset_index(drop=True)
t["win"] = np.where(t.entry_time < pd.Timestamp("2024-01-01", tz="UTC"), "OLD", "RECENT")
COST_R = (0.07 + 0.20 + 0.04) / t.risk          # approx round-trip cost in R (commission + spread + slip)
ndays = t.groupby("win").tday.nunique()
book = pd.read_parquet("research/trials/out/t4_book_main.parquet")
bdays = set((book.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.tz_localize(None).dt.normalize())
t["levels_day"] = t.tday.isin(bdays)
say(f"breaks 2019..2026H1: {len(t):,}; trading days {t.tday.nunique()}; LEVELS traded on {len(bdays)} days")

say("\n=== Q1 mean net r by causal score band (no TP, v1.2 exits); days% = share of days with >= 1 break in band")
bands = [0, 1, 2, 5, 10, 20, 30, 50, 100]
t["band"] = pd.cut(t.pct, bands, labels=[f"{a}-{b}%" for a, b in zip(bands[:-1], bands[1:])], include_lowest=True)
q1 = t.groupby(["win", "band"], observed=True).agg(n=("r", "size"), mean_r=("r", "mean"), win_pct=("r", lambda x: (x > 0).mean() * 100),
                                                     days=("tday", "nunique"))
q1["days%"] = q1["days"] / q1.index.get_level_values(0).map(ndays) * 100
say(q1.round(3).to_string())


def day_stats(p: pd.DataFrame, col: str = "r") -> dict:
    d = p.groupby("tday")[col].sum()
    k = int(np.ceil(0.1 * len(d)))
    mo = d.groupby(d.index.to_period("M")).sum()
    return {"trades": len(p), "days": len(d), "mean_r": p[col].mean(), "t_day": d.mean() / d.std(ddof=1) * np.sqrt(len(d)),
            "pos_days%": (d > 0).mean() * 100, "R_wo_top10%d": d.sort_values().iloc[:-k].sum(), "pos_months%": (mo > 0).mean() * 100}


say("\n=== Q2 hindsight upper bound: best-scored break of each day (one trade/day)")
best = t.loc[t.groupby("tday").p_raw.idxmax()]
rows = {}
for (w, lv), g in best.groupby(["win", "levels_day"]):
    rows[f"{w} {'LEVELS day' if lv else 'other day'}"] = day_stats(g)
say(pd.DataFrame(rows).T.round(3).to_string())

say("\n=== Q3 causal one-a-day: first break with score >= q-quantile of the previous 60 trading days' scores")
days = np.sort(t.tday.unique())
dpos = {d: i for i, d in enumerate(days)}
t["dix"] = t.tday.map(dpos)
scores_by_day = [t.p_raw.to_numpy()[t.dix.to_numpy() == i] for i in range(len(days))]
res3 = {}
picks = {}
for q in (0.80, 0.90, 0.95):
    thr = np.full(len(days), np.nan)
    for i in range(60, len(days)):
        thr[i] = np.quantile(np.concatenate(scores_by_day[i - 60:i]), q)
    ok = t.p_raw.to_numpy() >= thr[t.dix.to_numpy()]
    p = t[ok].sort_values("entry_time").groupby("tday").head(1)
    picks[q] = p
    for w, g in p.groupby("win"):
        s = day_stats(g)
        s["days_cov%"] = len(g.tday.unique()) / ndays[w] * 100
        res3[f"q{int(q*100)} {w}"] = s
say(pd.DataFrame(res3).T.round(3).to_string())

say("\n=== Q4 the same one-a-day picks with a take-profit at x R (approx: TP hit if mfe_r >= x; else the v1.2 exit)")
res4 = {}
for q, p in picks.items():
    for x in (0.5, 1.0, 1.5, 2.0):
        rr = np.where(p.mfe_r >= x, x - COST_R[p.index] + 0.0, p.r)
        g = p.assign(rt=rr)
        for w, gg in g.groupby("win"):
            s = day_stats(gg, "rt")
            res4[f"q{int(q*100)} TP{x} {w}"] = s
say(pd.DataFrame(res4).T.round(3).to_string())
say("\nnote: Q4 is an approximation (mfe_r ignores the order of high/low inside a bar and the exact TP fill).")
open(f"{OUT}/diag_selection.txt", "w", encoding="utf-8").write("\n".join(lines))
