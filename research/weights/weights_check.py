"""Family (level-group) weights for LEVELS. Plan: WEIGHT_PLAN.md (frozen, sha in WEIGHT_PLAN.sha256). Descriptive, not a trial.
    D:/trading_senior/.venv/Scripts/python.exe research/weights/weights_check.py
Same trades as the LEVELS book; only the size changes. Weights use the previous 12 months only
(all LEVELS trades exit the same NY day, so entry < month start means closed before it).
"""
from __future__ import annotations

import hashlib
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
TRI = os.path.join(HERE, "..", "trials")
OUT = os.path.join(HERE, "out")
PER = {"OLD 2020-23": ("2020-01-01", "2024-01-01"), "RECENT 2024-26H1": ("2024-01-01", "2026-07-01")}
INFO = {"HOLDOUT 2026-07..11-05 (info)": ("2026-07-01", "2026-11-06")}
GROUPS = ["ASIA", "H4", "PD", "PW", "ROUND"]
RULES = ["W0", "W1", "W2", "W3"]
NREP, SEED, MINN, SHRINK = 200, 20261208, 10, 30


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def holdout_groups(h):
    """Level group for HOLDOUT LEVELS trades (t12 saved them without it): rebuild candidates and match (entry_time, side)."""
    sys.path.insert(0, TRI)
    from run_t4 import COST  # noqa: E402
    from tsr import calendar as cal_mod, config  # noqa: E402
    from tsr.data import load_bars  # noqa: E402
    from tsr.pipeline import build_trades  # noqa: E402
    end = pd.Timestamp("2026-11-05 22:00", tz="UTC")
    bars = load_bars("XAUUSD", allow_lockbox=True); bars = bars[bars.index < end]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < end + pd.Timedelta(days=2)]
    t, _ = build_trades(bars, cal, COST, 25.0)
    t = t[t.entry_time >= "2026-07-01"]
    key = t.drop_duplicates(["entry_time", "side"]).set_index(["entry_time", "side"]).group
    amb = t.groupby(["entry_time", "side"]).group.nunique().gt(1).sum()
    g = [key.get((e, s), np.nan) for e, s in zip(h.entry_time, h.side)]
    return np.array(g, dtype=object), int(amb)


def load_book():
    b = pd.read_parquet(os.path.join(TRI, "out", "t11_book_Y_C.parquet"))[["entry_time", "side", "r", "w", "pnl", "group"]]
    e = pd.read_parquet(os.path.join(TRI, "out", "t12_engine_trades.parquet"))
    h = e[(e.src == "P1") & (e.entry_time >= "2026-07-01")][["entry_time", "side", "r", "w", "pnl"]].copy()
    h["group"], amb = holdout_groups(h)
    B = pd.concat([b, h], ignore_index=True).sort_values("entry_time", kind="stable").reset_index(drop=True)
    B["tday"] = tday(B.entry_time)
    B["month"] = B.entry_time.dt.tz_convert(None).dt.to_period("M")
    return B, amb, int(h.group.isna().sum())


def multipliers(B, gcode, rule):
    """per-trade multiplier; weights fixed at each month start from trades entered in the previous 12 months."""
    mult = np.ones(len(B))
    if rule == "W0":
        return mult
    pnl, mon = B.pnl.to_numpy(), B.month.to_numpy()
    td = B.tday.to_numpy()
    ng = len(GROUPS)
    for M in pd.period_range("2020-01", "2026-11", freq="M"):
        cur = mon == M
        if not cur.any():
            continue
        win = (mon >= M - 12) & (mon < M)
        g, p = gcode[win], pnl[win]
        n = np.bincount(g, minlength=ng); s = np.bincount(g, weights=p, minlength=ng)
        m_g = np.divide(s, n, out=np.zeros(ng), where=n > 0)
        m_all = p.mean() if len(p) else 0.0
        if rule == "W1":
            k = np.where(s < 0, 0.0, 1.0)
        elif rule == "W2":
            if m_all <= 0:
                k = np.ones(ng)
            else:
                k = np.clip(((n * m_g + SHRINK * m_all) / (n + SHRINK)) / m_all, 0.25, 2.0)
        else:  # W3 inverse daily-R volatility, business days of the window, zero-filled
            days = pd.bdate_range(M.start_time - pd.DateOffset(months=12), M.start_time - pd.Timedelta(days=1))
            pos = np.searchsorted(days.to_numpy(), td[win])
            ok = (pos < len(days)) & (days.to_numpy()[np.minimum(pos, len(days) - 1)] == td[win])
            k = np.ones(ng); inv = np.full(ng, np.nan)
            for j in range(ng):
                if n[j] >= MINN:
                    sel = (g == j) & ok
                    d = np.bincount(pos[sel], weights=p[sel], minlength=len(days))
                    sd = d.std(ddof=1)
                    inv[j] = 1 / sd if sd > 0 else np.nan
            v = np.isfinite(inv)
            if v.any():
                k[v] = inv[v] / inv[v].mean()
        k = np.where(n >= MINN, k, 1.0)
        mult[cur] = k[gcode[cur]]
    return mult


def metrics(B, mult, a, b):
    m = ((B.tday >= a) & (B.tday < b)).to_numpy()
    x = B[m]; k = mult[m]
    days = pd.bdate_range(a, pd.Timestamp(b) - pd.Timedelta(days=1))
    d = pd.Series(x.pnl.to_numpy() * k).groupby(x.tday.to_numpy()).sum().reindex(days, fill_value=0.0)
    eq = d.cumsum().to_numpy(); dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    mo = d.groupby(d.index.to_period("M")).sum()
    risk = (x.w.to_numpy() * k).sum()
    return {"sharpe": d.mean() / d.std(ddof=1) * np.sqrt(252) if d.std() > 0 else np.nan, "total": d.sum(), "max_dd": dd,
            "ret/dd": d.sum() / -dd if dd < 0 else np.nan, "R_per_risk": x.pnl.to_numpy() @ k / risk if risk > 0 else np.nan,
            "pos_mo%": (mo > 0).mean() * 100, "trades": len(x), "mean_mult": k.mean(),
            **{f"k_{g}": k[(x.group == g).to_numpy()].mean() for g in GROUPS}}


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "WEIGHT_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "WEIGHT_PLAN.sha256")).read().split()[0], "plan changed"
    os.makedirs(OUT, exist_ok=True)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    B, amb, miss = load_book()
    L = [f"=== Family weights check {pd.Timestamp.now()}  plan {h[:16]} (matches frozen)",
         f"book trades {len(B)} (HOLDOUT group: {miss} unmatched, {amb} ambiguous minute/side keys in candidates)"]
    B = B[B.group.isin(GROUPS)].reset_index(drop=True)
    gcode = B.group.map({g: i for i, g in enumerate(GROUPS)}).to_numpy()
    M = {r: multipliers(B, gcode, r) for r in RULES}
    res = {}
    for pn, (a, b) in {**PER, **INFO}.items():
        res[pn] = {r: metrics(B, M[r], a, b) for r in RULES}
        L += [f"\n--- {pn} ---", pd.DataFrame(res[pn]).T.round(3).to_string()]
    rng = np.random.default_rng(SEED)
    plac = {r: {pn: [] for pn in PER} for r in RULES[1:]}
    for _ in range(NREP):
        gs = rng.permutation(gcode)
        Bs = B.assign(group=np.array(GROUPS, dtype=object)[gs])
        for r in RULES[1:]:
            k = multipliers(Bs, gs, r)
            for pn, (a, b) in PER.items():
                plac[r][pn].append(metrics(Bs, k, a, b)["sharpe"])
    L.append("\nplacebo (shuffled family labels, 200 reps) Sharpe 50% / 95%:")
    for r in RULES[1:]:
        L.append(f"  {r}: " + "; ".join(f"{pn} {np.percentile(v, 50):.2f} / {np.percentile(v, 95):.2f}" for pn, v in plac[r].items()))
    L.append("\nsuccess rule (both periods): Sharpe >= W0 + 0.3; Sharpe > placebo 95%; ret/dd >= W0")
    passed = []
    for r in RULES[1:]:
        ok = {pn: (res[pn][r]["sharpe"] >= res[pn]["W0"]["sharpe"] + 0.3,
                   res[pn][r]["sharpe"] > np.percentile(plac[r][pn], 95),
                   res[pn][r]["ret/dd"] >= res[pn]["W0"]["ret/dd"]) for pn in PER}
        flag = all(all(v) for v in ok.values())
        L.append(f"  {r}: " + "; ".join(f"{pn} {''.join('P' if x else 'F' for x in v)}" for pn, v in ok.items()) + f"  => {'PASS' if flag else 'fail'}")
        if flag:
            passed.append(r)
    win = next((r for r in ("W1", "W3", "W2") if r in passed), None)
    L.append(f"\n=> {'winner: ' + win + ' (paper book in forward next to LEVELS)' if win else 'no rule passes: family-weights topic closed'}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUT, "weights_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
