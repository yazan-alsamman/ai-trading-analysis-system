"""Channel calls taken ONLY when they agree with the trend. Fixed 2026-11-25 before running.

FILTER grid (per channel): side × (close − EMA50 H1) / H1 ATR > T, T ∈ {0, 0.5, 1.0}; optionally also H4 EMA20 slope agrees.
MANAGEMENT grid: THEIRS (their SL, TP1) | W2 (SL 1.5 ATR, no TP, out 16:55 NY — v1.2-like) | W3 (SL 1.5 ATR, TP 2R, out 16:55).
  Market entry at the next open after the message, Raw costs, 48 h time stop.
SELECTION: the best of 18 combinations by avg net R on calls 2022–2024 (needs ≥ 60 trades).
GATE (checked once, on 2025–2026): ≥ 100 trades, avg net R ≥ +0.05, t ≥ 1.5. Also shown: the same choice on all calls (no filter),
  and how often the filtered trades fall on days when v1.2 also traded the same side (is it just v1.2 again?).
usage: python scripts/signals_trend_filter.py
"""
import numpy as np
import pandas as pd

from tsr import config, m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.levels import day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
D = m2r.load(allow_lockbox=True)
bars, arr, idx, lv = D.bars, D.arr, D.idx, D.lv
c, A = arr["close"], arr["atr_h1"]
md = [__doc__.replace("\n", "  \n")]

v12 = None
for p in (config.REPORTS / "lockbox_v12_trades.csv",):
    if p.exists():
        v12 = pd.read_csv(p, parse_dates=["entry_time"])

for slug in ("safepips", "wolf"):
    df = pd.read_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
    df = df[(df.rr1 > 0) & (df.rr1 <= 20)].reset_index(drop=True)
    i = idx.searchsorted(df.ts.dt.floor("min"), side="right") - 1
    ok = np.isfinite(A[i]) & np.isfinite(arr["ema50_h1"][i]) & np.isfinite(arr["ema20_h4_prev"][i])
    df, i = df[ok].reset_index(drop=True), i[ok]
    s, a = df.side.to_numpy().astype(float), A[i]
    trend = s * (c[i] - arr["ema50_h1"][i]) / a
    h4 = s * (arr["ema20_h4"][i] - arr["ema20_h4_prev"][i]) > 0
    fe = day_end_utc(pd.DatetimeIndex(lv["day"].to_numpy()[i]))
    first = (df.ts.dt.year <= 2024).to_numpy()

    def sim(sl_dist, tp_r, force):
        o = pd.DataFrame({"ts": idx[i], "side": df.side, "entry_type": "market", "sl_dist": sl_dist, "tp_r": tp_r,
                          "time_stop_bars": 2880})
        if force:
            o["force_exit_ts"] = fe
        r = simulate(bars, o, RAW)
        return np.where(r.filled, r.r, np.nan)

    M = {"THEIRS": sim(df.risk.to_numpy(), df.rr1.to_numpy(), False), "W2": sim(1.5 * a, np.nan, True),
         "W3": sim(1.5 * a, 2.0, True)}
    grid = []
    for T in (0.0, 0.5, 1.0):
        for use_h4 in (False, True):
            f = (trend > T) & (h4 if use_h4 else True)
            for mg, r in M.items():
                m1 = f & first & np.isfinite(r)
                if m1.sum() >= 60:
                    grid.append({"T": T, "H4 agrees": use_h4, "mgmt": mg, "n 2022-24": int(m1.sum()), "avg 2022-24": r[m1].mean()})
    G = pd.DataFrame(grid).sort_values("avg 2022-24", ascending=False)
    best = G.iloc[0]
    f = (trend > best["T"]) & (h4 if best["H4 agrees"] else True)
    r = M[best["mgmt"]]
    rows = []
    for lab, sel in (("CHOSEN filter", f), ("same mgmt, no filter", np.ones(len(df), bool))):
        for per, pm in (("2022-24 (choose)", first), ("2025-26 (check)", ~first)):
            x = r[sel & pm & np.isfinite(r)]
            rows.append({"set": lab, "period": per, "trades": len(x), "per week": len(x) / ((2.4 if pm is first else 1.85) * 52),
                         "win": np.mean(x > 0), "avg R": x.mean(), "total R": x.sum(),
                         "t": x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))})
    R = pd.DataFrame(rows)
    q = R[(R.set == "CHOSEN filter") & (R.period == "2025-26 (check)")].iloc[0]
    verdict = "PASS" if q.trades >= 100 and q["avg R"] >= 0.05 and q.t >= 1.5 else "FAIL"
    md += [f"\n## {slug}\n### Selection grid on 2022–24 (top 6 of {len(G)})\n", G.head(6).round(3).to_markdown(index=False),
           f"\nChosen: trend > {best['T']}, H4 agrees = {best['H4 agrees']}, management {best['mgmt']}\n", R.round(3).to_markdown(index=False),
           f"\n**{verdict}** on 2025–26: {q.trades} trades, avg {q['avg R']:+.3f}R, t {q.t:.2f}"]
    if v12 is not None:
        sel = f & ~first & np.isfinite(r)
        dd = pd.DataFrame({"d": df.ts[sel].dt.tz_convert("America/New_York").dt.date, "s": df.side[sel]})
        vv = pd.DataFrame({"d": pd.to_datetime(v12.entry_time, utc=True).dt.tz_convert("America/New_York").dt.date, "s": v12.side})
        both = dd.merge(vv.drop_duplicates(), on=["d", "s"], how="left", indicator=True)
        md.append(f"\nfiltered 2026 trades on a day when v1.2 traded the same side: {(both._merge == 'both').to_numpy()[(dd.d.astype(str) >= '2026-01-01').to_numpy()].mean():.0%}"
                  f" (v1.2 trade list covers 2026 only)")
(config.REPORTS / "signals_trend_filter.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
