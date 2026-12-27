"""TRIAD regime alarm (docs/REGIME_GATE.md, probation since 2026-11-30). Read-only: it never touches the EAs or the frozen services.

Rule (weekly, computed at the start of the NY trading week from the 20 previous complete trading days):
  cost/ATR = mean over 20 days of (median M1 bar spread + $0.07 commission) / H1 ATR at 16:00 NY
  ON  (cost/ATR <= 0.03): TREND and SWARM trade normally.
  OFF (cost/ATR  > 0.03): switch TREND and SWARM to shadow (paper); LEVELS stays live. The user does the switch by hand.
Also shown (information only): 20-day H1 ATR in $ vs $8 (the G-ATR line).

Usage:
  python scripts/triad_regime_alarm.py                 # live, reads GOLD M1 from the local MT5 terminal (read-only)
  python scripts/triad_regime_alarm.py --telegram      # same + sends the message through the .env bot
  python scripts/triad_regime_alarm.py --asof 2023-06-05 --research   # history check on the research bars
Writes data/live/triad_regime.json and appends data/live/triad_regime_log.csv.
"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

sys.path.insert(0, "src")
from tsr import config  # noqa: E402
from tsr.levels import htf_atr  # noqa: E402

CA_LINE, ATR_LINE, COMMISSION, NDAYS = 0.03, 8.0, 0.07, 20


def daily_features(bars: pd.DataFrame) -> pd.DataFrame:
    """One row per NY trading day (Sunday 18:00 NY belongs to Monday): median spread, H1 ATR at 16:00 NY, cost/ATR."""
    A = htf_atr(bars, "1h", 24).to_numpy()
    ny = bars.index.tz_convert("America/New_York").tz_localize(None)
    td = (ny + pd.Timedelta(hours=6)).normalize()
    df = pd.DataFrame({"td": td, "A": A, "spr": bars.spread.to_numpy(), "tod": ny.hour * 60 + ny.minute, "cal": ny.normalize()})
    day = df.groupby("td").agg(spr=("spr", "median"))
    day["A16"] = df[(df.cal == df.td) & (df.tod <= 16 * 60) & (df.tod >= 8 * 60)].groupby("td").A.last()
    day = day.dropna()
    day = day[day.index.day_of_week < 5]
    day["ca"] = (day.spr + COMMISSION) / day.A16
    return day


def state(bars: pd.DataFrame, asof: pd.Timestamp) -> dict:
    """State for the trading week that contains `asof` (NY date). Uses only trading days BEFORE that week's Monday."""
    day = daily_features(bars)
    monday = (asof - pd.Timedelta(days=asof.day_of_week)).normalize()
    past = day[day.index < monday].tail(NDAYS)
    if len(past) < NDAYS:
        raise SystemExit(f"need {NDAYS} complete trading days before {monday.date()}, have {len(past)}")
    ca20, atr20 = float(past.ca.mean()), float(past.A16.mean())
    return {"week": str(monday.date()), "from": str(past.index[0].date()), "to": str(past.index[-1].date()),
            "cost_atr_20d": round(ca20, 4), "h1_atr_20d": round(atr20, 2), "median_spread_20d": round(float(past.spr.median()), 3),
            "state": "ON" if ca20 <= CA_LINE else "OFF", "atr_line_info": "above $8" if atr20 >= ATR_LINE else "below $8",
            "atr_at_line_usd": round((float(past.spr.median()) + COMMISSION) / CA_LINE, 2)}


def text(s: dict) -> str:
    head = "🟢 TRIAD regime: ON" if s["state"] == "ON" else "🔴 TRIAD regime: OFF"
    act = ("TREND + SWARM: trade normally." if s["state"] == "ON" else
           "Switch TREND + SWARM to SHADOW (paper). LEVELS stays live.")
    return (f"<b>{head}</b> — week of {s['week']}\n"
            f"cost÷ATR (20d) {s['cost_atr_20d']:.4f}  (line 0.03)\n"
            f"H1 ATR (20d) ${s['h1_atr_20d']:.2f}  ({s['atr_line_info']}, info)\n"
            f"median spread ${s['median_spread_20d']:.3f} → OFF if H1 ATR falls below ≈ ${s['atr_at_line_usd']:.2f}\n{act}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof", help="NY date inside the week to evaluate (default: today)")
    ap.add_argument("--research", action="store_true", help="use the research M1 bars instead of MT5")
    ap.add_argument("--telegram", action="store_true", help="send the message through the .env bot")
    a = ap.parse_args()
    asof = pd.Timestamp(a.asof) if a.asof else pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
    if a.research:
        sys.path.insert(0, "scripts")
        from factory_common import load
        bars = load()["bars"]
    else:
        from tsr.live.feed import MT5Feed
        bars = MT5Feed("GOLD", days=45).bars
    s = state(bars, asof)
    msg = text(s)
    if a.research:                                  # history checks never write the live state files
        print(msg.replace("<b>", "").replace("</b>", ""))
        return
    out = config.DATA / "live"; out.mkdir(parents=True, exist_ok=True)
    (out / "triad_regime.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    log = out / "triad_regime_log.csv"
    pd.DataFrame([{**s, "computed_utc": str(pd.Timestamp.now(tz="UTC")), "source": "research" if a.research else "mt5"}]).to_csv(
        log, mode="a", header=not log.exists(), index=False)
    if a.telegram:
        from tsr.live.notify import Notifier
        Notifier().send(msg)
    print(msg.replace("<b>", "").replace("</b>", ""))


if __name__ == "__main__":
    main()
