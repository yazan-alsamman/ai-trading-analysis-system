"""Plan COMP_ROBUST_PLAN.md: one-at-a-time parameter variants of the composite strategy, raw (S2_T2_HEOD) and as BOOK4's fifth engine."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .cand_families2 import tf_bars, trend_sign
from .cand_lab import evaluate, load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT
from .mp_eval import take
from .new_engine_screen import equal_risk
from .range_build import day_vwap

PLAN = PKG / "plans" / "COMP_ROBUST_PLAN.md"
BASE = dict(tf="15min", ef=20, es=50, mf=12, ms=26, sg=9, lo=45, hi=65, vwap=True, trend="4h")
VARIANTS = {"original": {}, "tf 5m": {"tf": "5min"}, "tf 30m": {"tf": "30min"}, "EMA 10/30": {"ef": 10, "es": 30},
            "EMA 30/100": {"ef": 30, "es": 100}, "MACD 8/21/5": {"mf": 8, "ms": 21, "sg": 5},
            "MACD 19/39/9": {"mf": 19, "ms": 39, "sg": 9}, "RSI wide": {"lo": 40, "hi": 70}, "RSI narrow": {"lo": 50, "hi": 60},
            "no VWAP": {"vwap": False}, "no trend": {"trend": None}, "trend H1": {"trend": "1h"}}


def _ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def comp(b, vw_all, tr_cache, tf, ef, es, mf, ms, sg, lo, hi, vwap, trend):
    q = tf_bars(b, tf)
    m = q["m"].to_numpy(); c = q["c"].to_numpy()
    e1, e2 = _ema(c, ef), _ema(c, es)
    macd = _ema(c, mf) - _ema(c, ms); hist = macd - _ema(macd, sg); ph = np.r_[np.nan, hist[:-1]]
    d = np.diff(c, prepend=np.nan)
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=1 / 14, adjust=False).mean()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    buy = (e1 > e2) & (ph <= 0) & (hist > 0) & (rsi > lo) & (rsi < hi)
    sell = (e1 < e2) & (ph >= 0) & (hist < 0) & (rsi < 100 - lo) & (rsi > 100 - hi)
    if vwap:
        vw = vw_all[m]; buy &= c > vw; sell &= c < vw
    if trend:
        if trend not in tr_cache:
            tr_cache[trend] = trend_sign(b, trend)
        tr = tr_cache[trend][m]; buy &= tr > 0; sell &= tr < 0
    return pd.concat([pd.DataFrame({"m": m[buy], "side": 1}), pd.DataFrame({"m": m[sell], "side": -1})]
                     ).sort_values("m").reset_index(drop=True)


def main() -> None:
    sha = verify(PLAN)
    log_run("COMP_ROBUST", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load(); E = book4.engines(b)
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    M = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))]
    keyM = set(zip(M["m"], M["side"]))
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[(days >= "2018-01-01") & (days <= "2026-11-30")]
    names = ["MODEL", "$50", "ZONES", "LEVELS"]
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in names})
    start = {n: E[n]["t"].min() for n in names}
    k = days >= "2024-07-01"
    s4 = equal_risk(D, start, names, "2024-01")[k]
    sh4 = s4.mean() / s4.std() * np.sqrt(252)
    vw_all, tr_cache = day_vwap(b), {}
    stored = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit"])
    stored = set(map(tuple, stored[stored["exit"] == POOL_EXIT][["m", "side"]].to_numpy()))
    rows = []
    for name, ch in VARIANTS.items():
        c = comp(b, vw_all, tr_cache, **(BASE | ch))
        ev = evaluate(b, c)
        ev = ev[ev["exit"] == POOL_EXIT].copy()
        if name == "original":
            got = set(map(tuple, ev[["m", "side"]].to_numpy()))
            print("original reproduces the stored file:", got == stored, len(got), len(stored), flush=True)
            if got != stored:
                raise RuntimeError("original composite does not reproduce the stored trades")
        y = pd.to_datetime(ev["tday"]).dt.year
        x = ev[[kk not in keyM for kk in zip(ev["m"], ev["side"])]]
        D["COMP"] = x.groupby(pd.to_datetime(x["tday"]))["r"].sum().reindex(days, fill_value=0.0)
        s5 = equal_risk(D, start | {"COMP": pd.Timestamp("2016-01-01")}, names + ["COMP"], "2024-01")[k]
        row = {"variant": name, "per_day": len(ev) / pd.to_datetime(ev["tday"]).nunique(),
               "R_2019_23": ev.loc[(y >= 2019) & (y <= 2023), "r"].mean(), "R_2024_26": ev.loc[y >= 2024, "r"].mean(),
               "years_pos": int((ev.groupby(y)["r"].mean() > 0).sum()), "years": int(y.nunique()),
               "dSharpe_vs_BOOK4": s5.mean() / s5.std() * np.sqrt(252) - sh4}
        rows.append(row)
        print({kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in row.items()}, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "comp_robust.csv", index=False)
    v = R[R["variant"] != "original"]
    ok = int(((v["R_2024_26"] > 0) & (v["dSharpe_vs_BOOK4"] > 0)).sum())
    med = v["R_2024_26"].median(); orig = R.loc[R["variant"] == "original", "R_2024_26"].iloc[0]
    print(f"BOOK4 Sharpe {sh4:.3f} | variants passing both: {ok}/11 (need 8) | median R 2024-26 {med:.3f} vs half of original {orig / 2:.3f}")
    print("ROBUST" if ok >= 8 and med >= orig / 2 else "NOT ROBUST")
    log_run("COMP_ROBUST", "finished", plan=sha[:12], passing=ok)


if __name__ == "__main__":
    main()
