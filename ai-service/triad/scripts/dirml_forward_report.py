"""DIRML forward test report (stage A, recorder only). Read-only: MT5 bars + the recorder's decisions.csv + TRIAD signal logs.

For every recorded signal (|pred| > 3 x cost): entry = the half-hour's opening bid (as research), exit = price 60 min later
(open of the M1 bar at t0 + 60 min), y2 = return in V, R = (side * y2 - decision cost) / 6  (same proxy as reports/triad_p4.md).
Days are split by what TREND (INTRA-5) and SWARM (INTRA-F) did that trading day (18:00 NY start).
Kill/keep rule for the demo stage B is written in docs/DIRML_FORWARD.md. Writes reports/dirml_forward.md.
    .venv\\Scripts\\python.exe scripts\\dirml_forward_report.py
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tsr import config  # noqa: E402
from tsr.data import server_to_utc  # noqa: E402

AI = Path(os.environ.get("TSR_OLD_PROJECT", r"C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service"))
DEC = AI / "lab" / "live" / "data" / "decisions.csv"
SYMBOLS = {"XAUUSD": "GOLD", "US30": "#US30", "US500": "#USSPX500", "NAS100": "#USNDAQ100",
           "GER40": "#Germany40", "UK100": "#UK100", "JP225": "#Japan225"}
HOLD = pd.Timedelta(minutes=60)


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


def m1(mt5, sym, lo, hi):
    r = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M1, (lo - pd.Timedelta(days=1)).to_pydatetime(), (hi + pd.Timedelta(days=1)).to_pydatetime())
    if r is None or len(r) == 0:
        return pd.Series(dtype=float)
    d = pd.DataFrame(r)
    return pd.Series(d["open"].to_numpy(), index=pd.DatetimeIndex(server_to_utc(pd.Series(pd.to_datetime(d["time"], unit="s")))))


def stats(g):
    if not len(g):
        return {"trades": 0, "R/trade": np.nan, "total R": 0.0, "days": 0, "day t": np.nan}
    d = g.groupby("td").R.sum()
    t = d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 1 and d.std() > 0 else np.nan
    return {"trades": len(g), "R/trade": g.R.mean(), "total R": g.R.sum(), "days": len(d), "day t": t}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not DEC.exists():
        print("no decisions yet:", DEC); return
    d = pd.read_csv(DEC)
    d["t0"] = pd.to_datetime(d.t0_utc, utc=True)
    s = d[d.signal != 0].drop_duplicates(["t0", "market"]).copy()
    now = pd.Timestamp.now(tz="UTC")
    s = s[s.t0 + HOLD + pd.Timedelta(minutes=2) < now]
    import MetaTrader5 as mt5
    if not mt5.initialize():
        raise SystemExit(f"MT5 did not start: {mt5.last_error()}")
    px = {}
    for mk, g in s.groupby("market"):
        px[mk] = m1(mt5, SYMBOLS[mk], g.t0.min(), g.t0.max() + HOLD)
    mt5.shutdown()
    exit_px = []
    for r in s.itertuples():
        p = px.get(r.market, pd.Series(dtype=float))
        hit = p[p.index >= r.t0 + HOLD]
        exit_px.append(hit.iloc[0] if len(hit) and hit.index[0] < r.t0 + HOLD + pd.Timedelta(minutes=30) else np.nan)
    s["exit"] = exit_px
    s = s[np.isfinite(s.exit)]
    s["y2"] = (s.exit / s.open_bid - 1) * 1e4 / s.V_bp
    s["R"] = (s.signal * s.y2 - s.cost_dec) / 6.0
    s["td"] = tday(s.t0)

    def busy(name):
        f = config.DATA / "live" / name
        if not f.exists():
            return set()
        x = pd.read_csv(f)
        return set(tday(pd.to_datetime(x.sig_utc, unit="s", utc=True))) if len(x) else set()

    tr, sw = busy("intra5_signals_log.csv"), busy("intraf_signals_log.csv")
    s["TREND"] = s.td.isin(tr); s["SWARM"] = s.td.isin(sw)
    sets = {"all": s, "quiet (TREND+SWARM 0)": s[~s.TREND & ~s.SWARM], "TREND traded": s[s.TREND],
            "gold only, quiet": s[(s.market == "XAUUSD") & ~s.TREND & ~s.SWARM]}
    T = pd.DataFrame([{"set": k, **stats(g)} for k, g in sets.items()])
    by_day = s.groupby("td").agg(trades=("R", "size"), R=("R", "sum"), TREND=("TREND", "max"), SWARM=("SWARM", "max"))
    by_mk = s.groupby("market").R.agg(["size", "mean", "sum"])
    out = ["# DIRML forward test (stage A: recorder, no orders)", "",
           f"Decisions file: {DEC} — {d.t0.nunique():,} half-hours recorded, {len(d[d.signal != 0]):,} signals, "
           f"{len(s):,} closed (60 min passed). Updated {now:%Y-%m-%d %H:%M} UTC.", "",
           "R = (side × 60-min return in V − decision cost) / 6, entry at the half-hour opening bid (research proxy). "
           "Research 2026 reference: quiet days +0.066R/trade, TREND days +0.025R/trade.", "",
           T.round(3).to_markdown(index=False), "", "## By market", "", by_mk.round(3).to_markdown(), "",
           "## By day", "", by_day.round(2).to_markdown(), ""]
    (config.ROOT / "reports").mkdir(exist_ok=True)
    (config.ROOT / "reports" / "dirml_forward.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out[:8]))


if __name__ == "__main__":
    main()
