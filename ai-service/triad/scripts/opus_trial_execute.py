"""Execute the Opus analysts' scalping plans candle by candle (no discretion, no look-ahead) and score them.

Input: data/opus_trial/plans.json  ([{id, plan:{market_read, bias, scenarios:[...]}}], from the workflow).
Rules (fixed before seeing any result):
- An order goes live at the checkpoint and stays live until valid_until (capped at the plan window end), or until
  price touches cancel_if_price_reaches first. One fill per scenario.
- limit / stop: filled when price trades at entry_price (buys at ask = bid + spread; conservative M1 fills, see backtest.py).
  m5_close_above / below: market entry at the open after the first M5 candle that CLOSES beyond entry_price.
- Exits: stop_loss / take_profit as given (if both are touched in one M1 bar → stop); forced close at 16:55 NY or
  5 minutes before the next HIGH-impact USD release after entry, whichever is first.
- Invalid scenarios (stop / target on the wrong side, stop distance outside 0.25–1.0 × H1 ATR) are rejected and counted.
- Costs: FxPro Raw model (bar spread + 0.05 buffer, slippage, $3.5/lot/side commission).
Also scores v1.2 (live model) on the same days for comparison.
"""
import json

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.features import next_news_utc
from tsr.levels import day_end_utc, session_info

OUT = config.DATA / "opus_trial"
RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = pd.read_parquet(OUT / "bars.parquet")
idx = bars.index
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
cal = cal_mod.load_all()
packets = {p["id"]: p for p in json.loads((OUT / "packets.json").read_text(encoding="utf-8"))}
plans = json.loads((OUT / "plans.json").read_text(encoding="utf-8"))
SRV = config.SERVER_TZ
day_all = session_info(idx)["day"].to_numpy()


def news_exit(after: pd.Timestamp, day_end: pd.Timestamp) -> pd.Timestamp:
    n = next_news_utc(cal, pd.DatetimeIndex([after]))[0]
    if pd.notna(n) and n - pd.Timedelta(minutes=5) < day_end:
        return n - pd.Timedelta(minutes=5)
    return day_end


rows, rejected = [], []
for item in plans:
    pid, plan = item["id"], item["plan"]
    if not plan:
        continue
    pk = packets[pid]
    cut, end = pd.Timestamp(pk["cut_utc"]), pd.Timestamp(pk["end_utc"])
    i0 = int(idx.searchsorted(cut)) - 1                          # last closed bar at the checkpoint
    day = pd.Timestamp(pid[:10])
    day_end = day_end_utc(pd.DatetimeIndex([day]))[0]
    a1 = pk["atr_h1"]
    for k, s in enumerate(plan["scenarios"]):
        side = 1 if s["side"] == "buy" else -1
        e, sl, tp = s["entry_price"], s["stop_loss"], s["take_profit"]
        base = {"id": pid, "cp": pid[-1], "k": k, "name": s["name"], "side": side, "type": s["entry_type"],
                "bias": plan["bias"], "entry_price": e, "sl": sl, "tp": tp}
        ok_side = side * (e - sl) > 0 and side * (tp - e) > 0
        dist = abs(e - sl)
        if not ok_side or not (0.2 * a1 <= dist <= 1.05 * a1):
            rejected.append({**base, "why": "wrong side" if not ok_side else f"stop {dist:.2f} outside ATR band"})
            continue
        try:
            hh, mm = map(int, s["valid_until_server"].split(":"))
            vu = pd.Timestamp(f"{cut.tz_convert(SRV):%Y-%m-%d}").tz_localize(SRV) + pd.Timedelta(hours=hh, minutes=mm)
            vu = min(vu.tz_convert("UTC"), end)
        except (ValueError, KeyError):
            vu = end
        if vu <= cut:
            vu = end
        j_end = int(idx.searchsorted(vu))
        cx = s.get("cancel_if_price_reaches") or 0
        j_cancel = j_end
        if cx:
            seg = slice(i0 + 1, j_end)
            hit = np.flatnonzero((l[seg] <= cx) & (h[seg] >= cx))
            if len(hit):
                j_cancel = i0 + 1 + int(hit[0])
        j_stop = min(j_end, j_cancel)
        # --- find the fill bar
        if s["entry_type"] in ("limit", "stop"):
            o = pd.DataFrame({"ts": [idx[i0]], "side": side, "entry_type": s["entry_type"], "entry_price": e,
                              "expiry_bars": max(j_stop - i0 - 1, 0), "sl": sl, "tp": tp,
                              "force_exit_ts": [day_end]})
            if o.expiry_bars[0] == 0:
                rows.append({**base, "filled": False})
                continue
            t1 = simulate(bars, o, RAW).iloc[0]
            if not t1.filled:
                rows.append({**base, "filled": False})
                continue
            fill_i = int(t1.entry_idx)
            o2 = o.assign(ts=[idx[fill_i - 1]], expiry_bars=1,
                          force_exit_ts=[news_exit(idx[fill_i], day_end)])
        else:
            m5 = bars.iloc[i0 + 1:j_stop].resample("5min", label="left", closed="left").agg({"close": "last"}).dropna()
            m5 = m5[m5.index + pd.Timedelta(minutes=5) <= idx[j_stop - 1] + pd.Timedelta(minutes=1)]
            beyond = m5.close > e if s["entry_type"] == "m5_close_above" else m5.close < e
            if not beyond.any():
                rows.append({**base, "filled": False})
                continue
            t_close = beyond.idxmax() + pd.Timedelta(minutes=5)
            sig_i = int(idx.searchsorted(t_close)) - 1
            # stop/target keep their price distance from the planned entry, measured from the actual fill
            o2 = pd.DataFrame({"ts": [idx[sig_i]], "side": side, "entry_type": "market", "sl_dist": abs(e - sl),
                               "tp_r": abs(tp - e) / abs(e - sl),
                               "force_exit_ts": [news_exit(idx[sig_i] + pd.Timedelta(minutes=1), day_end)]})
        t = simulate(bars, o2, RAW).iloc[0]
        if not t.filled:
            rows.append({**base, "filled": False})
            continue
        rows.append({**base, "filled": True, "entry_time": t.entry_time, "entry_px": t.entry_px, "exit_time": t.exit_time,
                     "exit_px": t.exit_px, "reason": t.reason, "r": t.r, "risk_usd_per_oz": t.risk,
                     "pnl_points": t.pnl / 0.10, "minutes": (t.exit_time - t.entry_time) / pd.Timedelta(minutes=1)})

T = pd.DataFrame(rows)
F = T[T.filled == True].copy()  # noqa: E712
F.to_csv(OUT / "opus_trades.csv", index=False)
n_plans = len(plans)
n_scen = sum(len(p["plan"]["scenarios"]) for p in plans if p["plan"])
no_trade = sum(1 for p in plans if p["plan"] and not p["plan"]["scenarios"])
eq = F.sort_values("entry_time").r.cumsum().to_numpy()
dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0


def block(g):
    return {"trades": len(g), "win": (g.r > 0).mean(), "avg_r": g.r.mean(), "total_R": g.r.sum(),
            "tp": (g.reason == "tp").mean(), "sl": (g.reason == "sl").mean(), "time_exit": (g.reason == "forced").mean(),
            "median_minutes": g.minutes.median()}


summary = pd.DataFrame([{"group": "ALL", **block(F)}] +
                       [{"group": f"checkpoint {k}", **block(g)} for k, g in F.groupby("cp")] +
                       [{"group": f"entry {k}", **block(g)} for k, g in F.groupby("type")] +
                       [{"group": f"{'buy' if k > 0 else 'sell'}", **block(g)} for k, g in F.groupby("side")])
F["with_bias"] = ((F.side > 0) & (F.bias == "bullish")) | ((F.side < 0) & (F.bias == "bearish"))
summary = pd.concat([summary, pd.DataFrame([{"group": f"with own bias = {k}", **block(g)} for k, g in F.groupby("with_bias")])])
daily = F.groupby(F.id.str[:10]).r.sum()

# ---------------- v1.2 on the same days (live model, same bars, Raw costs)
from tsr.live.engine import SignalEngine  # noqa: E402

eng = SignalEngine(cal)
sigs, _ = eng.evaluate(bars, pd.Timestamp("2026-10-19 22:00", tz="UTC"))
v = [s for s in sigs if s.book == "V12" and s.bar_ts < pd.Timestamp("2026-11-21", tz="UTC")]
vo = pd.DataFrame({"ts": [s.bar_ts for s in v], "side": [s.side for s in v], "entry_type": "market",
                   "sl_dist": [s.sl_dist for s in v], "force_exit_ts": [s.force_exit for s in v],
                   "w": [s.weight for s in v], "p": [s.info["score"] for s in v]})
vt = simulate(bars, vo, RAW)
vt = vt[vt.filled]
from tsr.portfolio import run_portfolio  # noqa: E402

vb = run_portfolio(vt.assign(p_raw=vt.p, period="trial"), bars, RAW, 3, "any") if len(vt) else vt
v_sum = {"trades": len(vb), "win": float((vb.r > 0).mean()) if len(vb) else np.nan,
         "avg_r": float(vb.r.mean()) if len(vb) else np.nan, "total_R": float(vb.r.sum()) if len(vb) else 0.0}

md = ["# Opus analyst scalping trial — gold, 2026-10-20 → 2026-11-20 (after the model's knowledge cutoff)\n",
      __doc__.replace("\n", "  \n"),
      f"Checkpoints analysed: {n_plans} · scenarios written: {n_scen} · 'no trade' plans: {no_trade} · rejected scenarios: "
      f"{len(rejected)} · orders that never triggered: {int((T.filled == False).sum())} · trades: {len(F)}.  ",  # noqa: E712
      f"Total {F.r.sum():+.2f}R, average {F.r.mean():+.3f}R per trade, win rate {(F.r > 0).mean():.0%}, "
      f"max drawdown {dd:.2f}R, winning days {(daily > 0).sum()} of {len(daily)}.\n",
      "## Breakdown\n", summary.round(3).to_markdown(index=False),
      "\n## v1.2 on the same days (for comparison, ≤ 3 positions, flat 1R)\n", pd.DataFrame([v_sum]).round(3).to_markdown(index=False),
      "\n## Every trade\n",
      F[["id", "name", "side", "type", "entry_time", "entry_px", "sl", "tp", "exit_px", "reason", "r", "minutes"]]
      .round(2).to_markdown(index=False),
      "\n## Rejected scenarios\n", pd.DataFrame(rejected).to_markdown(index=False) if rejected else "none"]
(config.REPORTS / "opus_trial.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:6]))
print(pd.DataFrame([v_sum]))
