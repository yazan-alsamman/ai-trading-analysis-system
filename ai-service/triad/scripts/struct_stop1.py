"""STRUCT-STOP-1 (research_v3/experiments/registered/STRUCT-STOP-1.md): structural stops + far/structural targets on
TRIAD's own entries. usage: python -u scripts/struct_stop1.py [smoke]
"""
import itertools
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import triad_smooth as TSM  # noqa: E402
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import LEVEL_COLS, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402

OUT = config.ROOT / "research_v3/experiments/STRUCT-STOP-1_results.md"
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
WIN = {"DEV 2019-23": ("2019-01-01", "2023-12-31"), "2024": ("2024-01-01", "2024-12-31"),
       "2025": ("2025-01-01", "2025-12-31"), "2026": ("2026-01-01", "2026-11-05")}
TEST = ("2024", "2025", "2026")
LS, TS_ = (15, 30, 60), ("2R", "3R", "4R", "LVL")


def evaluate(T, days):
    k, _ = TSM.run(T, 30)
    d = TSM.daily(T, k, days)
    out = {}
    for w, (lo, hi) in WIN.items():
        lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
        g = T[k & (T.d >= lo_).to_numpy() & (T.d <= hi_).to_numpy()]
        out[w] = {"trades": len(g), "win %": (g.r > 0).mean() * 100, "R/trade": g.r.mean(),
                  **UB.metrics(d[(d.index >= lo_) & (d.index <= hi_)])}
    return out


def main():
    pd.set_option("display.width", 400); pd.set_option("display.max_columns", 40)
    D = load(); bars = D["bars"]; idx = bars.index
    T = TSM.book()
    if SMOKE:
        T = T[T.t >= "2026-06-01"].reset_index(drop=True)
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    days = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    assert (idx[T.e.to_numpy()] == pd.DatetimeIndex(T.t)).all(), "TRIAD entry index does not match the bars"

    lv = build_levels(bars, 25.0)
    A = htf_atr(bars, "1h", 24).to_numpy()
    s_ = T.side.to_numpy().astype(float); b = T.e.to_numpy() - 1
    c, a = bars.close.to_numpy()[b], A[b]
    lvm = np.column_stack([lv[col].to_numpy()[b] for col in LEVEL_COLS])
    dl = (lvm - c[:, None]) * s_[:, None]                       # > 0: level ahead of the trade, in $
    ts = idx[b]
    cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][b])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)

    res = {"BASE (live exits)": evaluate(T, days)}
    stops = []
    for L, tg in itertools.product(LS, TS_):
        t0 = time.time()
        lo_L = bars.low.rolling(L).min().to_numpy()[b]; hi_L = bars.high.rolling(L).max().to_numpy()[b]
        ext = np.where(s_ > 0, lo_L - 0.1 * a, hi_L + 0.1 * a)
        dist = np.clip(s_ * (c - ext), 0.3 * a, 2.0 * a)
        sl = c - s_ * dist
        o = pd.DataFrame({"ts": ts, "side": T.side.to_numpy().astype(int), "entry_type": "market", "sl": sl,
                          "time_stop_bars": 0, "force_exit_ts": fe})
        if tg == "LVL":
            ahead = np.where(dl >= dist[:, None], dl, np.inf).min(axis=1)
            o["tp"] = np.where(np.isfinite(ahead), c + s_ * ahead, np.nan)
            o["tp_r"] = np.where(np.isfinite(ahead), np.nan, 2.0)
        else:
            o["tp_r"] = float(tg[0])
        t = simulate(bars, o, COST)
        ok = t.filled.to_numpy() & (t.entry_idx.to_numpy() == T.e.to_numpy())
        T2 = T.assign(r=t.r.to_numpy(), x=t.exit_idx.to_numpy())[ok].reset_index(drop=True)
        T2["x"] = T2.x.astype(int)
        nm = f"STRUCT L{L} {tg}"
        res[nm] = evaluate(T2, days)
        stops.append({"arm": nm, "filled %": ok.mean() * 100, "median stop $": np.median(dist), "median stop / H1 ATR": np.median(dist / a),
                      "clipped at 0.3": (dist <= 0.3 * a + 1e-9).mean(), "clipped at 2.0": (dist >= 2.0 * a - 1e-9).mean(),
                      "LVL target found": np.isfinite(o.tp).mean() if tg == "LVL" else np.nan})
        print(nm, f"{time.time() - t0:.0f}s", {w: round(v["Sharpe"], 2) for w, v in res[nm].items()}, flush=True)

    R = pd.DataFrame([{"arm": k, "window": w, **m} for k, ws in res.items() for w, m in ws.items()])
    ST = pd.DataFrame(stops)
    arms = [k for k in res if k.startswith("STRUCT")]
    best = max(arms, key=lambda k: np.nan_to_num(res[k]["DEV 2019-23"]["Sharpe"], nan=-9))
    B, X = res["BASE (live exits)"], res[best]
    n1 = sum(X[y]["Sharpe"] > B[y]["Sharpe"] for y in TEST)
    rx, rb = sum(X[y]["totR"] for y in TEST), sum(B[y]["totR"] for y in TEST)
    ok = n1 >= 2 and rx >= 0.9 * rb
    ver = (f"- chosen on DEV: **{best}** (DEV Sharpe {X['DEV 2019-23']['Sharpe']:.2f} vs BASE {B['DEV 2019-23']['Sharpe']:.2f})\n"
           f"- 1 Sharpe beats BASE in {n1}/3 test years: " + ", ".join("%s %.2f vs %.2f" % (y, X[y]["Sharpe"], B[y]["Sharpe"]) for y in TEST) +
           f" -> {'ok' if n1 >= 2 else 'FAIL'}\n- 2 total R 2024-26 {rx:.0f} vs BASE {rb:.0f} ({rx / rb:.0%}) -> {'ok' if rx >= 0.9 * rb else 'FAIL'}\n"
           f"\n**{'RECOMMEND forward shadow' if ok else 'NOT recommended'}**")
    md = ["# STRUCT-STOP-1 results\n", "Spec: research_v3/experiments/registered/STRUCT-STOP-1.md\n",
          "## Stop sizes per arm\n", ST.round(3).to_markdown(index=False), "\n## All arms (TRIAD book, v1.2 R units, cap 30)\n",
          R.round(2).to_markdown(index=False), "\n## Registered decision\n", ver]
    if not SMOKE:
        OUT.write_text("\n".join(md), encoding="utf-8")
    cols = ["arm", "window", "trades", "win %", "R/trade", "totR", "Sharpe", "maxDD", "longest DD days", "pos days %", "pos months", "top10 days % of R"]
    print(ST.round(3).to_string(index=False)); print(R[cols].round(2).to_string(index=False)); print(ver)


if __name__ == "__main__":
    main()
