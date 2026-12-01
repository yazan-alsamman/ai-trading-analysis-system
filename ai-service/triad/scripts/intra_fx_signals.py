"""INTRA-F-X step 1 (docs/INTRA_FX.md): the old project's ENTRY MOMENTS on two feeds, no outcomes.
Run with the OLD project's interpreter from its folder (its code is imported read-only, never edited):
    cd ai-service
    .venv\\Scripts\\python.exe triad\\scripts\\intra_fx_signals.py --feed fxpro|inzo
Writes <TSR_DATA or triad\\data>\\processed\\intra_fx_sig_<feed>.parquet:
    family, group, time_utc (close of the signal bar), dir, entry, stop, tp, level, behaviour."""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path.cwd()))
from app.config import instruments, signal_specs  # noqa: E402
from app.levels import discover as ld  # noqa: E402
from app.levels import events as lev  # noqa: E402
from app.levels import families as fm  # noqa: E402
from app.research import gold_exam as ge  # noqa: E402
from app.research import gold_lab as gl  # noqa: E402
from app.research import gold_live as glive  # noqa: E402
from app.strategies.rules import candidates  # noqa: E402

_DATA = Path(__import__("os").environ.get("TSR_DATA", Path(__file__).resolve().parents[1] / "data"))
OUT = _DATA / "processed"
FX_EXPORT = _DATA / "raw" / "GOLD_M1_201501020000_202611052359.csv"


def lab_moments(fr, cx):
    parts = [gl.ny_momentum(cx), gl.news_830(cx), gl.extreme_bar(cx), gl.ema_cross(cx), gl.ema_cross(cx, reverse=True),
             gl.rsi2(cx, fr), gl.levels_4h(cx), gl.pivots(cx), gl.reopen_gap(cx), gl.spread_spike(cx)]
    s = pd.concat(parts, ignore_index=True)
    s = s[(s.i > 5) & (s.risk > 0) & (s.i < len(cx.c) - 1)]
    return pd.DataFrame({"family": "LAB:" + s.strategy, "group": "lab", "i": s.i.to_numpy(), "dir": s.dir.to_numpy(),
                         "entry": s.entry.to_numpy(), "stop": s.entry.to_numpy() - s.dir.to_numpy() * s.risk.to_numpy(),
                         "tp": np.where(np.isfinite(s.tp_r), s.entry + s.dir * s.risk * s.tp_r, np.nan),
                         "level": np.nan, "behaviour": ""})


def strat_moments(fr, cx):
    inst = instruments()[gl.SYM]; m_close = cx.m["close_utc"].to_numpy(); out = []
    for name in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"):
        spec = signal_specs()[name]; e = fr[spec.frame]
        cs = [c for c in candidates(fr, inst, spec) if c.state == "ARMED"]
        if not cs:
            continue
        close = e["close_utc"].to_numpy()[[c.idx for c in cs]]
        i = np.searchsorted(m_close, close)
        ok = (i < len(m_close)) & (m_close[np.minimum(i, len(m_close) - 1)] == close)
        d = pd.DataFrame({"family": "S:" + name, "group": "strat", "i": i, "dir": [c.sign for c in cs],
                          "entry": [c.entry for c in cs], "stop": [c.sl for c in cs],
                          "tp": [c.tp if c.tp is not None else np.nan for c in cs],
                          "level": [c.level if c.level is not None else np.nan for c in cs], "behaviour": ""})[ok]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def level_moments(fr, cx):
    fams = fm.all_families(cx, fr)
    days = ld.period_days(cx, np.ones(len(cx.c), bool))
    out = []
    for fam in fams:
        s = lev.signals(cx, fam, days)
        if len(s):
            out.append(pd.DataFrame({"family": "LV:" + s.family.astype(str) + ":" + s.behaviour.astype(str), "group": "levels",
                                     "i": s.i.to_numpy(), "dir": s.dir.to_numpy(), "entry": np.nan, "stop": s["stop"].to_numpy(),
                                     "tp": s.target.to_numpy(), "level": s.level.to_numpy(), "behaviour": s.behaviour.to_numpy()}))
    return pd.concat(out, ignore_index=True)


def six_moments(fr, cx_unused, start):
    _, every, _, cx = glive.five_trades(fr, start=start, with_round=True)
    return pd.DataFrame({"family": "SIX:" + every.strategy, "group": "six", "i": every.i.to_numpy(), "dir": every.dir.to_numpy(),
                         "entry": every.entry.to_numpy(), "stop": every.entry.to_numpy() - every.dir.to_numpy() * every.risk.to_numpy(),
                         "tp": np.nan, "level": every.level.to_numpy(), "behaviour": "break"}), cx


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--feed", choices=["fxpro", "inzo"], required=True)
    a = ap.parse_args(); t0 = time.time()
    if a.feed == "fxpro":
        fr = ge.frames_from_lines(glive.fx_lines(FX_EXPORT)); start = glive.FX_START
    else:
        fr = gl.load(); start = pd.Timestamp("2016-02-01", tz="UTC")
    cx = gl.context(fr); print(a.feed, "frames", len(cx.c), "5m bars", round(time.time() - t0), "s", flush=True)
    parts = []
    for name, fn in (("lab", lambda: lab_moments(fr, cx)), ("strat", lambda: strat_moments(fr, cx)),
                     ("levels", lambda: level_moments(fr, cx))):
        try:
            p = fn(); parts.append(p); print(name, len(p), round(time.time() - t0), "s", flush=True)
        except Exception as e:  # noqa: BLE001
            print(name, "FAILED", type(e).__name__, e, flush=True)
    try:
        p, cx6 = six_moments(fr, cx, start)
        p["time_utc"] = pd.to_datetime(cx6.m["close_utc"].to_numpy()[p.i.to_numpy()], utc=True); print("six", len(p), flush=True)
    except Exception as e:  # noqa: BLE001
        p = None; print("six FAILED", type(e).__name__, e, flush=True)
    S = pd.concat(parts, ignore_index=True)
    S["time_utc"] = pd.to_datetime(cx.m["close_utc"].to_numpy()[S.i.to_numpy().astype(int)], utc=True)
    if p is not None:
        S = pd.concat([S, p], ignore_index=True)
    S = S[S.time_utc >= start].drop(columns="i").reset_index(drop=True)
    S.to_parquet(OUT / f"intra_fx_sig_{a.feed}.parquet")
    print("total", len(S), S.time_utc.min(), S.time_utc.max(), round(time.time() - t0), "s")
    print(S.family.value_counts().to_string())


if __name__ == "__main__":
    main()
