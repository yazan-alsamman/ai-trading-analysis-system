"""Reversal model as its own trading layer, with better entries / exits (2026-11-25). Rules and gate fixed before running.

Signals: reversal-model candidates in the top 2% of their wait-k model (k = 0, 1, 2, 3), one per extreme (the first that
qualifies). Trade OPPOSITE to the move into the extreme. A = H1 ATR at the extreme; "beyond" = on the far side of the extreme.
  L1 MARKET, no target  : next M1 open; SL = extreme + 0.1 A beyond; no TP, closed 16:55 NY / 5 min before high USD news.
  L2 MARKET, TP 2 A     : as L1 with TP 2 A from the entry.
  L3 RETEST, TP 1.5 A   : limit order at 0.15 A inside the extreme (waits for price to come back near it), live 60 min;
                          SL = extreme + 0.15 A beyond (≈ 0.3 A risk); TP 1.5 A from the entry.
  L4 RETEST, no target  : as L3 without TP.
Layer at 0.5R next to frozen v1.2 (signals opposite an open v1.2 position are dropped). Raw costs.
GATE: layer net positive in OOS 2019–22 and VALID 2023–25 AND combined return ÷ max DD above v1.2's in both.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import day_end_utc, session_info

cal = cal_mod.load()
RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD")
idx = bars.index
day = session_info(idx)["day"].to_numpy()
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")
S = pd.concat([pd.read_parquet(config.DATA / "reversal" / f"scores_k{k}.parquet") for k in (0, 1, 2, 3)])
S = S[(S.period != "train-only") & (S.pct <= 2)].sort_values(["t_ext", "k"]).drop_duplicates("t_ext")
S = S.reset_index(drop=True)
S["period"] = S.period.replace({"VALID 2023-25": "VALID 2023-26"})   # same label as the v1.2 book
side = -S.dirn.to_numpy()                         # trade against the move
A = S.atr_h1.to_numpy()
ext = S.ext.to_numpy()
ts = pd.DatetimeIndex(S.ts)
fe = day_end_utc(day[S.m1_i.to_numpy()])
nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
beyond = -side                                    # direction from the price towards / past the extreme
variants = {
    "L1 MARKET, no target": dict(entry_type="market", sl=ext + beyond * 0.1 * A, tp_r=np.nan),
    "L2 MARKET, TP 2A": dict(entry_type="market", sl=ext + beyond * 0.1 * A, tp_dist=2.0 * A),
    "L3 RETEST, TP 1.5A": dict(entry_type="limit", entry_price=ext - beyond * 0.15 * A, expiry_bars=60,
                               sl=ext + beyond * 0.15 * A, tp_dist=1.5 * A),
    "L4 RETEST, no target": dict(entry_type="limit", entry_price=ext - beyond * 0.15 * A, expiry_bars=60,
                                 sl=ext + beyond * 0.15 * A, tp_r=np.nan),
}


def curve(d):
    out = {}
    for per, g in d.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g.pnl.sum(), dd, g.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out


base = curve(v12)
ve, vx, vs = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
rows, verdict = [], {}
for name, kw in variants.items():
    o = pd.DataFrame({"ts": ts, "side": side, "force_exit_ts": fe, "period": S.period.to_numpy()})
    for k_, v in kw.items():
        if k_ != "tp_dist":
            o[k_] = v
    t = simulate(bars, o.drop(columns="period"), RAW)
    t["period"] = o.period.to_numpy()
    if "tp_dist" in kw:                           # TP fixed in price from the planned entry → convert to R per trade
        risk_plan = np.abs((o.entry_price if "entry_price" in o else pd.Series(S.close_d)) - o.sl).to_numpy()
        o["tp_r"] = kw["tp_dist"] / np.maximum(risk_plan, 1e-9)
        t = simulate(bars, o.drop(columns="period"), RAW)
        t["period"] = o.period.to_numpy()
    t = t[t.filled & ((t.side * (t.entry_px - t.sl0)) > 0)].copy()
    ok = [not (vs[(ve <= e) & (vx >= e)] != sd).any() for e, sd in zip(t.entry_idx, t.side)]
    t = t[ok]
    t["pnl"] = 0.5 * t.r
    comb = curve(pd.concat([v12[["entry_time", "period", "pnl"]], t[["entry_time", "period", "pnl"]]]))
    for per in ("OOS 2019-22", "VALID 2023-26"):
        g = t[t.period == per]
        dly = g.groupby(g.entry_time.dt.normalize()).r.sum()
        rows.append({"variant": name, "period": per, "signals": int((S.period == per).sum()), "trades": len(g),
                     "per_week": len(g) / ((4 if per.startswith("OOS") else 3) * 52),
                     "win": (g.r > 0).mean(), "avg_r_net": g.r.mean(), "day_t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)),
                     "median_risk_$": g.risk.median(),
                     "v1.2_ret_dd": base[per][2], "combined_ret_dd": comb.get(per, (0, 0, np.nan))[2],
                     "added_R": comb.get(per, (0,))[0] - base[per][0]})
R = pd.DataFrame(rows)
for name in R.variant.unique():
    g = R[R.variant == name].set_index("period")
    verdict[name] = bool(((g.avg_r_net > 0) & (g.combined_ret_dd > g["v1.2_ret_dd"])).all())
md = ["# Reversal model as a trading layer (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      f"Signals (top 2%, one per extreme): {len(S):,}.\n", R.round(3).to_markdown(index=False),
      "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in verdict.items())]
(config.REPORTS / "reversal_layer.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
