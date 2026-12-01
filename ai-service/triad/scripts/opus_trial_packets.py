"""Build the day-by-day analysis packets for the "Opus analyses and trades" trial (gold, 2026-10-20 → 2026-11-20).

Each packet contains ONLY bars that closed before its checkpoint (no future data):
  A = 02:00 New York (end of Asia, before London)  — plan valid until 08:00 NY
  B = 08:00 New York (before the New York session)  — plan valid until 12:00 NY
Files per packet (data/opus_trial/packets/<day>_<A|B>/): h4.csv h1.csv m15.csv m5.csv (chart data, server time),
levels.json, context.md (numbers, levels, news, rules). PNG charts are drawn by scripts/opus_trial_charts.py.
The month is after the analyst model's knowledge cutoff (June 2026), so it cannot "remember" the outcome.
"""
import json

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.levels import build_levels, htf_atr

OUT = config.DATA / "opus_trial"
PK = OUT / "packets"
PK.mkdir(parents=True, exist_ok=True)
SRV = config.SERVER_TZ
NY = "America/New_York"
bars = pd.read_parquet(OUT / "bars.parquet")
lv = build_levels(bars, round_step=25.0)
atr_h1 = htf_atr(bars, "1h", 24)
cal = cal_mod.load_all()
usd = cal[(cal.currency == "USD") & (cal.importance >= 2)].copy()
usd["ts"] = usd.ts.dt.tz_convert("UTC")


def ohlc(b, rule):
    return b.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def to_srv(df):
    d = df.copy()
    d.index = d.index.tz_convert(SRV).tz_localize(None)
    d.index.name = "time_server"
    return d.round(2)


def daily(b):
    day = lv["day"].reindex(b.index)
    g = b.groupby(day.to_numpy())
    return pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})


packets = []
for d in pd.bdate_range("2026-10-20", "2026-11-20"):
    for cp, (h_cut, h_end) in {"A": (2, 8), "B": (8, 12)}.items():
        cut = pd.Timestamp(d.date()).tz_localize(NY) + pd.Timedelta(hours=h_cut)
        end = pd.Timestamp(d.date()).tz_localize(NY) + pd.Timedelta(hours=h_end)
        cut, end = cut.tz_convert("UTC"), end.tz_convert("UTC")
        b = bars[bars.index < cut]
        if len(b) == 0 or (cut - b.index[-1]) > pd.Timedelta(minutes=30):
            continue                                      # market closed / holiday
        last = b.iloc[-1]
        i = len(b) - 1
        L = lv.iloc[i]
        a1 = float(atr_h1.iloc[i])
        dd = daily(b).iloc[:-1].tail(15)                  # completed trading days
        tr = np.maximum(dd.high - dd.low, np.maximum((dd.high - dd.close.shift()).abs(), (dd.low - dd.close.shift()).abs()))
        a_d1 = float(tr.tail(14).mean())
        today = b[lv["day"].iloc[:len(b)].to_numpy() == L["day"]]
        levels = {"previous_day_high": L.pdh, "previous_day_low": L.pdl, "previous_week_high": L.pwh,
                  "previous_week_low": L.pwl, "asia_high": L.ash, "asia_low": L.asl,
                  "today_high_so_far": float(today.high.max()), "today_low_so_far": float(today.low.min())}
        levels = {k: round(float(v), 2) for k, v in levels.items() if pd.notna(v)}
        p = float(last.close)
        rounds = [r for r in np.arange(np.floor((p - 2 * a_d1) / 25) * 25, p + 2 * a_d1 + 25, 25)]
        levels["round_numbers"] = [float(r) for r in rounds]
        day_end = pd.Timestamp(d.date()).tz_localize(NY) + pd.Timedelta(hours=16, minutes=55)
        news = usd[(usd.ts >= cut - pd.Timedelta(hours=8)) & (usd.ts <= day_end.tz_convert("UTC"))]
        pid = f"{d.date()}_{cp}"
        folder = PK / pid
        folder.mkdir(exist_ok=True)
        to_srv(ohlc(b, "4h").tail(60)).to_csv(folder / "h4.csv")
        to_srv(ohlc(b, "1h").tail(72)).to_csv(folder / "h1.csv")
        to_srv(ohlc(b, "15min").tail(96)).to_csv(folder / "m15.csv")
        m5 = to_srv(ohlc(b, "5min").tail(72))
        m5.to_csv(folder / "m5.csv")
        (folder / "levels.json").write_text(json.dumps(levels, indent=1), encoding="utf-8")
        t_srv = lambda t: f"{t.tz_convert(SRV):%H:%M} server / {t.tz_convert(NY):%H:%M} NY"  # noqa: E731
        lines = [f"# Gold (XAUUSD) — analysis checkpoint {pid}",
                 f"Now: {cut.tz_convert(SRV):%Y-%m-%d %H:%M} server time (MT5 clock, Europe/Athens) = "
                 f"{cut.tz_convert(NY):%Y-%m-%d %H:%M} New York. All bars below closed before this moment.",
                 f"Last price (bid close): {p:.2f}. Typical spread: {b.spread.tail(1440).median():.2f}.",
                 f"ATR(24) of H1: {a1:.2f} $   |   ATR(14) daily: {a_d1:.2f} $   (1 'point' = 0.10 $)",
                 f"Plan window: your orders can trigger from now until {t_srv(end)}. Every open trade is closed at the "
                 f"latest at 16:55 NY, and 5 minutes before any HIGH-impact USD release.",
                 "", "## Key levels (price, distance from last price)"]
        for k, v in levels.items():
            if k != "round_numbers":
                lines.append(f"- {k}: {v:.2f} ({v - p:+.2f})")
        lines.append("- round numbers ($25 grid): " + ", ".join(f"{r:.0f}" for r in rounds))
        lines += ["", "## Last completed trading days (open, high, low, close, range)"]
        for k, r in dd.tail(5).iterrows():
            lines.append(f"- {pd.Timestamp(k):%Y-%m-%d}: O {r.open:.2f} H {r.high:.2f} L {r.low:.2f} C {r.close:.2f} "
                         f"(range {r.high - r.low:.2f})")
        lines += ["", "## Today so far (since 18:00 NY yesterday)",
                  f"open {today.open.iloc[0]:.2f}, high {today.high.max():.2f}, low {today.low.min():.2f}, last {p:.2f}",
                  "", "## USD calendar (importance 3 = high, 2 = medium), recent and upcoming today"]
        if len(news):
            for r in news.sort_values("ts").itertuples():
                when = "PAST" if r.ts < cut else "UPCOMING"
                act = "" if pd.isna(r.actual) else f" actual {r.actual} vs forecast {r.forecast}"
                lines.append(f"- {t_srv(r.ts)} [{when}] imp {r.importance}: {r.event}{act if when == 'PAST' else ''}")
        else:
            lines.append("- none")
        lines += ["", "## Last 6 hours, M5 bars (server time, O H L C)", "```", m5.to_csv(), "```"]
        (folder / "context.md").write_text("\n".join(lines), encoding="utf-8")
        packets.append({"id": pid, "dir": str(folder), "cut_utc": str(cut), "end_utc": str(end), "price": p,
                        "atr_h1": round(a1, 2), "end_text": t_srv(end)})
(OUT / "packets.json").write_text(json.dumps(packets, indent=1), encoding="utf-8")
print(len(packets), "packets;", packets[0]["id"], "→", packets[-1]["id"])
