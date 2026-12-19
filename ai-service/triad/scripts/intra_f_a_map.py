"""INTRA-F Phase A — feasibility map for fixed-dollar stops (docs/INTRA_F.md). Design window 2025-07 → 2025-12 only. One run.
Writes reports/intra_f_a_map.md."""
import sys
from itertools import combinations

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
c, h, l, A, mins, tday = D["c"], D["h"], D["l"], D["A"], D["mins"], D["day"]
R = pd.read_parquet(P / "intra5_rows.parquet")
R = R[(R.entry_time >= pd.Timestamp("2025-07-01", tz="UTC")) & (R.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))].reset_index(drop=True)
i = R.i.to_numpy(); s = R.side.to_numpy()
assert (idx[R.entry_idx.to_numpy()] == pd.DatetimeIndex(R.entry_time)).all()
cal = cal_mod.load_all()
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
# M5 ATR(14) of the last completed M5 bar at the signal close
m5 = bars[["high", "low", "close"]].resample("5min", label="left", closed="left").agg({"high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift()
tr = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
atr5 = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().to_numpy()
k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8 // 1, (idx[i] + pd.Timedelta(minutes=1)).asi8 // 1, side="right") - 1
atr5_i = atr5[k5]
low15 = np.array([l[j - 14:j + 1].min() for j in i]); high15 = np.array([h[j - 14:j + 1].max() for j in i])
inv_px = np.where(s > 0, c[i] - low15, high15 - c[i])
F = pd.read_parquet(P / "quiet_fade_forecast.parquet").set_index("day")
vq = pd.Series(tday[i]).map(F.pred_q).to_numpy()
spr = np.asarray(COST.effective_spread(bars["spread"]))
ndays = R.entry_time.dt.tz_convert("America/New_York").dt.date.nunique()


def bucket(x, edges, labels):
    return pd.Series(pd.cut(x, edges, labels=labels, right=False).astype(str), index=R.index)


rows_all = []
for stop in (10.0, 15.0, 20.0):
    C = pd.DataFrame(index=R.index)
    C["stop_atr"] = bucket(stop / A[i], [-np.inf, 0.7, 1.0, 1.5, np.inf], ["<0.7", "0.7-1", "1-1.5", ">=1.5"])
    C["noise"] = bucket(atr5_i / stop, [-np.inf, 0.15, 0.3, np.inf], ["<0.15", "0.15-0.3", ">=0.3"])
    C["inv"] = bucket(inv_px / stop, [-np.inf, 0.5000001, 1.0000001, np.inf], ["<=0.5", "0.5-1", ">1"])
    C["session"] = np.select([mins[i] < 480, mins[i] < 840], ["ASIA", "LDN"], "NY")
    C["vol_q"] = np.where(mins[i] >= 480, pd.Series(vq).map(lambda q: f"Q{int(q)}" if np.isfinite(q) else "n/a"), "n/a")
    C["trig"] = np.where(R.with_trigger == 1, "with", "against")
    C["ctype"] = np.where(R.ctype == 0, "PULLBACK", "LEVEL")
    for ex, kw in (("NONE", {}), ("TP2", {"tp_r": 2.0}), ("TP3", {"tp_r": 3.0}), ("TIME120", {"time_stop_bars": 120})):
        o = pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": stop, "force_exit_ts": fe, **kw})
        t = simulate(bars, o, COST)
        f = t.filled.to_numpy()
        ei = t.entry_idx.to_numpy().astype(int)
        cost = (spr[ei] + COST.slip_market + np.where(t.reason.to_numpy() == "sl", COST.slip_stop, 0.0)
                + 2 * COST.commission_per_unit_side) / stop
        net = t.r.to_numpy()
        mfe_r = t.mfe_r.to_numpy()
        L = C.assign(net=net, gross=net + cost, sl_first=(t.reason.to_numpy() == "sl") & (mfe_r < 1.0))[f]
        rows_all.append(("ALL", "-", stop, ex, L))
        dims = list(C.columns)
        for k in (1, 2):
            for dd in combinations(dims, k):
                for key, g in L.groupby(list(dd)):
                    key = key if isinstance(key, tuple) else (key,)
                    rows_all.append((" & ".join(f"{a}={b}" for a, b in zip(dd, key)), k, stop, ex, g))
        print(stop, ex, "done", flush=True)


def summ(name, k, stop, ex, g):
    n = len(g)
    return {"cell": name, "k": k, "stop $": stop, "exit": ex, "n": n, "rows/day": n / ndays, "gross R": g.gross.mean(),
            "net R": g.net.mean(), "t": g.net.mean() / (g.net.std() / np.sqrt(n)) if n > 2 else np.nan,
            "P(stop before 1R)": g.sl_first.mean()}


T = pd.DataFrame([summ(*r) for r in rows_all])
cells = T[T.cell != "ALL"]
viable = cells[(cells["gross R"] >= 0.05) & (cells["net R"] > 0) & (cells.t >= 2.0) & (cells["rows/day"] >= 10)].copy()
viable["score"] = viable["net R"] * np.sqrt(viable["rows/day"])
viable = viable.sort_values("score", ascending=False)
base = T[T.cell == "ALL"].drop(columns=["cell", "k"])
md = [open("docs/INTRA_F.md", encoding="utf-8").read().split("## Phase A")[1].join(["## Phase A", ""]),
      f"\n# Results (one run)\nDesign window rows: {len(R)} ({ndays} trading days). Cells looked at: {len(cells)}.\n",
      "## Baseline: all rows (both sides)\n", base.round(3).to_markdown(index=False),
      f"\n## VIABLE cells: {len(viable)}\n", viable.head(30).round(3).to_markdown(index=False) if len(viable) else "none",
      "\n## Single conditions, stop $15, exits NONE and TP2\n",
      cells[(cells.k == 1) & (cells["stop $"] == 15.0) & cells.exit.isin(["NONE", "TP2"])].round(3).to_markdown(index=False),
      "\n## Best 20 cells overall by net R (any n ≥ 5 rows/day), for context\n",
      cells[cells["rows/day"] >= 5].sort_values("net R", ascending=False).head(20).round(3).to_markdown(index=False)]
verdict = "STOP — no viable cell" if not len(viable) else f"GO — {len(viable)} viable cells"
md.append(f"\n# Phase A verdict: **{verdict}**")
(config.REPORTS / "intra_f_a_map.md").write_text("\n".join(md), encoding="utf-8")
T.to_csv(config.REPORTS / "intra_f_a_map_cells.csv", index=False)
pd.set_option("display.width", 250)
print(base.round(3).to_string(index=False)); print(verdict)
print(viable.head(25).round(3).to_string(index=False))
