"""Nasdaq research round (user 2026-11-26: "research only"). Ideas and gates fixed BEFORE running.

BASE = NQ v1.1: v1.2-style level breaks (PD, PW, ASIA, H4, ROUND ≈1% grid), own LightGBM (v1.2 params/features, label = net R > 0
under v1.2 exits), top 2% of scores → market entry, SL 1 × H1 ATR, TP 3R, out 5 min before USD high news / 16:55 NY, ≤ 3
positions, 1R. Walk-forward 2019–2025; every config with 3 model seeds (seed 0 = LightGBM default); gates on the 3-seed MEAN.
Judged on OOS 2020–22 (choose) and VALID 2023–25 (check); 2019 is used only as the first year of rolling thresholds.
IDEA 1 ROLL: threshold for year Y = 98th percentile of the walk-forward scores of the previous 12 months (causal), instead of the
  fixed 98th percentile of 2019–22 scores (FIX). Aim: keep the number of trades stable when the score distribution drifts.
IDEA 2 Nasdaq-specific levels (all known before the bar): previous CASH session (09:30–16:00 NY) high / low, today's OVERNIGHT
  (18:00–09:30) high / low live from 09:30, previous cash CLOSE (16:00), today's cash OPEN (09:30) live from 09:31.
  ADD = BASE + these; SWAP = these replace ASIA.
IDEA 3 confluence on Nasdaq: v1.2 picks breaking 1 vs ≥ 2 levels in the same bar (description).
GATE vs BASE-FIX, both periods: total R ≥ BASE × 1.10, R per trade ≥ BASE − 0.02, max DD no worse than BASE × 1.20.
2026 (Nasdaq lockbox already used by v1.1): only a config that passes gets ONE look at 2026 (`--final CONFIG`), as for gold.
"""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import PARAMS, trades_from_events
from tsr.portfolio import run_portfolio
from tsr.setups import LEVEL_GROUPS

FINAL = "--final" in sys.argv
ni = INSTRUMENTS["NAS100"]
COST = ni["cost"]
nq = load_bars("NAS100", allow_lockbox=FINAL)
cal = cal_mod.load_all() if FINAL else cal_mod.load()
lv = build_levels(nq, round_step=ni["round_step"])
atr = htf_atr(nq, "1h", 24).to_numpy()
c = nq.close.to_numpy()
pc = nq.close.shift().to_numpy()
mins = lv["mins"].to_numpy()
dkey = lv["day"].to_numpy()

cash = (mins >= 930) & (mins < 1320)
g = nq[cash].groupby(dkey[cash]).agg(h=("high", "max"), l=("low", "min"), c=("close", "last"), o=("open", "first"))
prev = g.shift(1)
on = mins < 930
go = nq[on].groupby(dkey[on]).agg(h=("high", "max"), l=("low", "min"))
live930 = mins >= 930
NQL = {"CASH": {"pch": prev.h.reindex(dkey).to_numpy(), "pcl": prev.l.reindex(dkey).to_numpy()},
       "ON": {"onh": np.where(live930, go.h.reindex(dkey).to_numpy(), np.nan), "onl": np.where(live930, go.l.reindex(dkey).to_numpy(), np.nan)},
       "PCC": {"pcc": prev.c.reindex(dkey).to_numpy()},
       "COPEN": {"copen": np.where(mins >= 931, g.o.reindex(dkey).to_numpy(), np.nan)}}
BASE = {gname: {col: lv[col].to_numpy() for col in cols} for gname, cols in LEVEL_GROUPS.items()}
CODES = {gname: n for n, gname in enumerate(list(LEVEL_GROUPS) + list(NQL))}


def level_set(name):
    if name == "ADD":
        return {**BASE, **NQL}
    if name == "SWAP":
        return {**{k: v for k, v in BASE.items() if k != "ASIA"}, **NQL}
    return dict(BASE)


def events(groups):
    ok = (mins >= 30) & (mins < 22 * 60)
    rows = []
    for gname, cols in groups.items():
        for col, L in cols.items():
            for kind, mask in (("break_up", (pc < L) & (c > L)), ("break_down", (pc > L) & (c < L))):
                i = np.flatnonzero(mask & ok)
                i = i[i > 0]
                if len(i):
                    rows.append(pd.DataFrame({"i": i, "group": gname, "level_col": col, "level": L[i], "kind": kind}))
    ev = pd.concat(rows, ignore_index=True)
    ev["day"] = dkey[ev.i.to_numpy()]
    ev = ev.sort_values("i").drop_duplicates(["day", "level_col", "kind", "level"], keep="first")
    return ev.drop(columns="day").reset_index(drop=True)


CACHE = {}


def pool(levels):
    if levels not in CACHE:
        t, X = trades_from_events(nq, cal, COST, events(level_set(levels)), lv=lv, round_step=ni["round_step"], k=1.5,
                                  group_code=CODES)
        CACHE[levels] = (t, X)
    return CACHE[levels]


def wf(t, X, seed, last_year=2025):
    year = t.entry_time.dt.year.to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in range(2019, last_year + 1):
        tr, te = year < Y, year == Y
        if te.any():
            p[te] = LGBMClassifier(**PARAMS, random_state=seed or None).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return p


def select(t, p, mode):
    ts = t.entry_time
    if mode == "FIX":
        ref = p[(ts.dt.year >= 2019) & (ts.dt.year <= 2022) & np.isfinite(p)]
        return p >= np.quantile(ref, 0.98)
    sel = np.zeros(len(t), bool)
    s = pd.Series(p, index=ts).dropna().sort_index()
    for Y in range(2020, int(ts.dt.year.max()) + 1):
        lo = pd.Timestamp(f"{Y - 1}-01-01", tz="UTC")
        ref = s[(s.index >= lo) & (s.index < pd.Timestamp(f"{Y}-01-01", tz="UTC"))].to_numpy()
        m = (ts.dt.year == Y).to_numpy()
        sel[m] = p[m] >= np.quantile(ref, 0.98)
    return sel


def book(t, sel):
    s = t[sel & (t.entry_time.dt.year >= 2020)].reset_index(drop=True)
    o = s[["ts", "side", "entry_type", "sig_i", "p_raw", "force_exit_ts", "group"]].copy()
    o["sl_dist"] = atr[s.sig_i.to_numpy()]
    o["tp_r"] = 3.0
    tt = simulate(nq, o, COST)
    tt = tt[tt.filled].copy()
    tt["period"] = "x"
    d = run_portfolio(tt, nq, COST, 3, "any")
    return d, s


def stats(d):
    out = {}
    for per, m in (("OOS 2020-22", d.entry_time.dt.year.between(2020, 2022)), ("VALID 2023-25", d.entry_time.dt.year.between(2023, 2025)),
                   ("2026", d.entry_time >= pd.Timestamp(config.LOCKBOX_START))):
        r = d.r[m].to_numpy()
        eq = np.cumsum(r)
        yrs = {"OOS 2020-22": 3, "VALID 2023-25": 3, "2026": 0.85}[per]
        out[f"{per} trades/wk"] = len(r) / (yrs * 52)
        out[f"{per} avg R"] = r.mean() if len(r) else np.nan
        out[f"{per} total R"] = r.sum()
        out[f"{per} maxDD"] = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(r) else 0.0
    return out


if not FINAL:
    rows, conf = [], []
    for levels in ("BASE", "ADD", "SWAP"):
        t, X = pool(levels)
        for seed in range(3):
            p = wf(t, X, seed)
            t = t.assign(p_raw=p)
            for mode in ("FIX", "ROLL"):
                d, s = book(t, select(t, p, mode))
                rows.append({"config": f"{levels}-{mode}", "seed": seed, **stats(d)})
                print(rows[-1], flush=True)
                if levels == "BASE" and mode == "FIX":
                    key = pd.Series(list(zip(t.sig_i, t.side)))
                    nb = key.map(key.value_counts()).to_numpy()
                    dd = d.merge(pd.DataFrame({"entry_idx": t.entry_idx, "side": t.side, "n_bar": nb}).drop_duplicates(["entry_idx", "side"]),
                                 on=["entry_idx", "side"], how="left")
                    for per, m in (("OOS 2020-22", dd.entry_time.dt.year.between(2020, 2022)), ("VALID 2023-25", dd.entry_time.dt.year.between(2023, 2025))):
                        for k, mm in (("1 level", dd.n_bar == 1), ("≥2 levels", dd.n_bar >= 2)):
                            x = dd.r[m & mm]
                            conf.append({"seed": seed, "period": per, "picks": k, "trades": len(x), "avg R": x.mean()})
    R = pd.DataFrame(rows)
    Mn = R.groupby("config", sort=False).mean(numeric_only=True).drop(columns="seed")
    b = Mn.loc["BASE-FIX"]
    verdict = {}
    for cfg, r in Mn.iterrows():
        if cfg == "BASE-FIX":
            continue
        verdict[cfg] = all(r[f"{q} total R"] >= 1.10 * b[f"{q} total R"] and r[f"{q} avg R"] >= b[f"{q} avg R"] - 0.02
                           and r[f"{q} maxDD"] >= 1.20 * b[f"{q} maxDD"] for q in ("OOS 2020-22", "VALID 2023-25"))
    Mn["gate"] = ["(base)" if k == "BASE-FIX" else ("PASS" if verdict[k] else "FAIL") for k in Mn.index]
    C = pd.DataFrame(conf).groupby(["period", "picks"]).mean(numeric_only=True).drop(columns="seed")
    md = [__doc__.replace("\n", "  \n"), "## 3-seed means\n", Mn.drop(columns=[c for c in Mn.columns if c.startswith("2026")]).round(3).to_markdown(),
          "\n## Idea 3 — confluence on Nasdaq (BASE-FIX picks, 3-seed mean)\n", C.round(3).to_markdown(),
          "\n## All runs\n", R.drop(columns=[c for c in R.columns if c.startswith("2026")]).round(3).to_markdown(index=False)]
    (config.REPORTS / "nq_research.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[1:5]))
