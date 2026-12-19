"""Reversal after the 08:30 New York news spike (2026-11-25; found by the reversal model: ~85% of its best signals are 08:00–10:00 NY).
Rules and gate fixed before running. Gold M1, FxPro Raw costs. A = H1 ATR(24) at the release. "pre" = open of the release minute.
Events: days with a HIGH-impact USD release at exactly 08:30 NY (several releases at 08:30 count once).

R1-50  FADE AFTER 15 MIN, TP half way: at the close of minute 15 after the release, if price has moved ≥ 1 A from "pre" (direction
       = sign of close − pre), sell (buy) against it at the next open. SL = the post-news extreme + 0.1 A. TP = 50% retrace of the
       spike (pre + 0.5 × (extreme − pre)). Max 120 min; closed at 16:55 NY at the latest.
R1-100 same, TP = full retrace back to "pre".
R2     CONFIRMED FADE: within 60 min after the release, once the spike (from pre to its extreme, ≥ 1 A) has retraced 30% from the
       extreme, enter against it at the next open. SL = extreme + 0.1 A. TP = back to "pre". Max 120 min.
Controls: (a) the same R1-50 / R2 rules at 08:30 NY on days WITHOUT any high-impact USD release 08:00–09:30 NY;
          (b) R1-FOLLOW: at minute 15, go WITH the spike, SL = 50% retrace, TP = 1 more spike length (is fading better than following?).
GATE: net positive in OOS 2019–22 and VALID 2023–25, AND v1.2 + layer (0.5R) return ÷ max DD above v1.2 in both. Then one 2026 test.
"""
import sys

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import day_end_utc, htf_atr, session_info

FINAL = "--final" in sys.argv
RAW = INSTRUMENTS["XAUUSD"]["cost"]
cal = cal_mod.load_all() if FINAL else cal_mod.load()
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
idx = bars.index
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
A_all = htf_atr(bars, "1h", 24).to_numpy()
day = session_info(idx)["day"].to_numpy()
NY = "America/New_York"

hi3 = cal[(cal.currency == "USD") & (cal.importance >= 3)].copy()
hi3["ny"] = hi3.ts.dt.tz_convert(NY)
rel = hi3[(hi3.ny.dt.hour == 8) & (hi3.ny.dt.minute == 30)]
news_days = set(rel.ny.dt.date)
busy = hi3[(hi3.ny.dt.hour * 60 + hi3.ny.dt.minute >= 480) & (hi3.ny.dt.hour * 60 + hi3.ny.dt.minute <= 570)]
busy_days = set(busy.ny.dt.date)
all_days = pd.Series(idx.tz_convert(NY).date).unique()
t_news = [pd.Timestamp(f"{d} 08:30").tz_localize(NY).tz_convert("UTC") for d in sorted(news_days)]
t_ctrl = [pd.Timestamp(f"{d} 08:30").tz_localize(NY).tz_convert("UTC") for d in all_days
          if d not in busy_days and pd.Timestamp(d).weekday() < 5]


def build(times, rule):
    rows = []
    for t0 in times:
        i0 = int(idx.searchsorted(t0))
        if i0 >= len(idx) - 200 or idx[i0] != t0:
            continue
        a = A_all[i0]
        if not np.isfinite(a):
            continue
        pre = o[i0]
        end_day = day_end_utc(pd.DatetimeIndex([pd.Timestamp(day[i0])]))[0]
        if rule in ("R1-50", "R1-100", "R1-FOLLOW"):
            j = i0 + 14
            if idx[j] - t0 != pd.Timedelta(minutes=14):
                continue
            s = np.sign(c[j] - pre)
            ext = h[i0:j + 1].max() if s > 0 else l[i0:j + 1].min()
            size = s * (ext - pre)
            if s == 0 or abs(c[j] - pre) < 1.0 * a:
                continue
            if rule == "R1-FOLLOW":
                rows.append((idx[j], int(s), pre + 0.5 * (ext - pre), c[j] + s * size, end_day))
            else:
                tp = pre + 0.5 * (ext - pre) if rule == "R1-50" else pre
                rows.append((idx[j], int(-s), ext + s * 0.1 * a, tp, end_day))
        else:  # R2
            s = np.sign(c[i0 + 4] - pre)
            if s == 0:
                continue
            ext = pre
            for j in range(i0, min(i0 + 60, len(idx))):
                ext = max(ext, h[j]) if s > 0 else min(ext, l[j])
                size = s * (ext - pre)
                if size >= 1.0 * a and s * (ext - c[j]) >= 0.3 * size:
                    rows.append((idx[j], int(-s), ext + s * 0.1 * a, pre, end_day))
                    break
    o_ = pd.DataFrame(rows, columns=["ts", "side", "sl", "tp", "force_exit_ts"])
    o_["entry_type"] = "market"
    o_["time_stop_bars"] = 120
    return o_


def per_of(ts):
    y = ts.dt.year
    return np.where(y >= 2026, "2026", np.where(y >= 2023, "VALID 2023-26", np.where(y >= 2019, "OOS 2019-22", "early 2016-18")))


if FINAL:
    v12 = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"]).assign(period="2026")
else:
    v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")


def curve(d):
    out = {}
    for per, g in d.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g.pnl.sum(), dd, g.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out


base = curve(v12)
rows, verdict = [], {}
tests = [("R1-50 (news days)", t_news, "R1-50"), ("R1-100 (news days)", t_news, "R1-100"), ("R2 confirmed (news days)", t_news, "R2"),
         ("R1-FOLLOW (news days, control)", t_news, "R1-FOLLOW"), ("R1-50 (NO-news days, control)", t_ctrl, "R1-50"),
         ("R2 (NO-news days, control)", t_ctrl, "R2")]
if FINAL:
    tests = [x for x in tests if x[0] in sys.argv[2:]] or tests
for name, times, rule in tests:
    od = build(times, rule)
    t = simulate(bars, od, RAW)
    t = t[t.filled & ((t.side * (t.entry_px - t.sl0)) > 0) & ((t.side * (t.tp0 - t.entry_px)) > 0)].copy()
    t["period"] = per_of(t.entry_time)
    t["pnl"] = 0.5 * t.r
    comb = curve(pd.concat([v12[["entry_time", "period", "pnl"]], t[["entry_time", "period", "pnl"]]]))
    for per, g in t.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).r.sum()
        rows.append({"test": name, "period": per, "events": len(g), "per_month": len(g) / max(g.entry_time.dt.to_period("M").nunique(), 1),
                     "win": (g.r > 0).mean(), "tp_hit": (g.reason == "tp").mean(), "avg_r_net": g.r.mean(),
                     "t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)) if len(dly) > 2 else np.nan,
                     "median_risk_$": g.risk.median(), "median_tp_R": ((g.tp0 - g.entry_px).abs() / g.risk).median(),
                     "v1.2_ret_dd": base.get(per, (np.nan,) * 3)[2], "combined_ret_dd": comb.get(per, (np.nan,) * 3)[2]})
R = pd.DataFrame(rows)
for name in R.test.unique():
    g = R[(R.test == name) & R.period.isin(["OOS 2019-22", "VALID 2023-26", "2026"])].set_index("period")
    verdict[name] = bool(len(g) and ((g.avg_r_net > 0) & (g.combined_ret_dd > g["v1.2_ret_dd"])).all())
md = [f"# Reversal after the 08:30 NY news spike — {'2026 ONE-SHOT' if FINAL else 'development'}\n", __doc__.replace("\n", "  \n"),
      f"News days: {len(t_news)}; control days: {len(t_ctrl)}.\n", R.round(3).to_markdown(index=False),
      "\n" + "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in verdict.items())]
(config.REPORTS / ("news_reversal_2026.md" if FINAL else "news_reversal.md")).write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
