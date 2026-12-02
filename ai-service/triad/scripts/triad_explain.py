"""triad-explain/0.1: build TRIAD's answer for one chart analysis (docs/TRIAD_EXPLAIN.md).

The backend's vision model only identifies the chart (symbol, timeframe, last candle); the backend aligns that candle to its
own M1 feed and sends the exact UTC time. Every number in the response comes from TRIAD's bars and models; the LLM only
phrases it. This file builds the response; the HTTP service around it (POST /explain on the VPS) is a later step.

usage (offline, for samples):  python scripts/triad_explain.py request.json [--out response.json]
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np
import pandas as pd

SCHEMA = "triad-explain/0.1"
TF_MIN = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}
MAX_RANGE_MIN = {"M1": 6 * 60, "M5": 24 * 60, "M15": 3 * 1440, "M30": 3 * 1440, "H1": 3 * 1440, "H4": 3 * 1440}
TOL = {"close": 1.0, "high": 2.0, "low": 2.0}          # $ tolerance between the backend's candle and TRIAD's
SYMBOLS = {"XAUUSD", "GOLD"}
DISCLAIMER = {"en": "TRIAD is an automated engine in a demo / forward test. This is an explanation of its model, "
                    "not a recommendation.",
              "ar": "TRIAD محرّك آلي بمرحلة تجربة (demo / forward test). هاد شرح لقرارات الموديل، مش توصية."}


class ExplainError(Exception):
    def __init__(self, http: int, code: str, message: str):
        super().__init__(message)
        self.http, self.code, self.message = http, code, message


def _ts(s: str) -> pd.Timestamp:
    t = pd.Timestamp(s)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def validate(req: dict) -> dict:
    if req.get("schema") != SCHEMA:
        raise ExplainError(400, "bad_schema", f"schema must be {SCHEMA}")
    for k in ("chart_analysis_id", "symbol", "timeframe", "last_candle", "range_start_utc"):
        if k not in req:
            raise ExplainError(400, "missing_field", k)
    if str(req["symbol"]).upper() not in SYMBOLS:
        raise ExplainError(422, "unsupported_symbol", "TRIAD covers gold (XAUUSD) only")
    tf = req["timeframe"]
    if tf not in TF_MIN:
        raise ExplainError(422, "unsupported_timeframe", f"timeframe must be one of {list(TF_MIN)}")
    lc = req["last_candle"]
    t_open = _ts(lc["open_utc"])
    if t_open.minute % min(TF_MIN[tf], 60) or (TF_MIN[tf] >= 60 and t_open.minute):
        raise ExplainError(400, "bad_candle_time", "last_candle.open_utc is not on a candle boundary")
    t_start = _ts(req["range_start_utc"])
    span = (t_open + pd.Timedelta(minutes=TF_MIN[tf]) - t_start).total_seconds() / 60
    if span <= 0 or span > MAX_RANGE_MIN[tf]:
        raise ExplainError(422, "range_too_long", f"range must be > 0 and ≤ {MAX_RANGE_MIN[tf]} minutes for {tf}")
    return {"tf": tf, "t_open": t_open, "t_end": t_open + pd.Timedelta(minutes=TF_MIN[tf]), "t_start": t_start,
            "span_min": int(span), "lang": req.get("lang", "ar")}


def align(bars: pd.DataFrame, req: dict, v: dict) -> dict:
    """TRIAD's own candle at the same UTC time vs the backend's; refuses when they disagree."""
    m = bars[(bars.index >= v["t_open"]) & (bars.index < v["t_end"])]
    if m.empty:
        raise ExplainError(404, "no_bars", "TRIAD has no bars for that candle (market closed or outside its data)")
    ours = {"open": float(m.open.iloc[0]), "high": float(m.high.max()), "low": float(m.low.min()),
            "close": float(m.close.iloc[-1])}
    lc = req["last_candle"]
    diff = {k: round(ours[k] - float(lc[k]), 2) for k in ("open", "high", "low", "close") if lc.get(k) is not None}
    ok = all(abs(diff[k]) <= TOL[k] for k in TOL if k in diff)
    out = {"ok": ok, "triad_candle": {k: round(x, 2) for k, x in ours.items()}, "diff_usd": diff,
           "tolerance_usd": TOL, "complete": len(m) == TF_MIN[v["tf"]]}
    if not ok:
        raise ExplainError(409, "alignment_failed", json.dumps(out))
    return out


def build(req: dict, bars: pd.DataFrame, cal, arts: dict, mom_fn=None, open_positions=None) -> dict:
    """bars: TRIAD's M1 bars (≥ 130 days of warm-up before range_start). Returns the triad-explain/0.1 response."""
    import triad_why as TW                      # scripts/ on sys.path
    from tsr.live import chart as CH
    t0 = time.perf_counter()
    v = validate(req)
    a = align(bars, req, v)
    B = bars[bars.index < v["t_end"]]
    rec = TW.recent(B, cal, arts, minutes=v["span_min"], mom_fn=mom_fn, keep_near=3, n_top_signal=8)
    snap = CH.snapshot(B, cal, arts.get("LEVELS"), arts.get("TREND"), recent={})
    last_close = B.index[-1] + pd.Timedelta(minutes=1)
    in_last = {(v["t_open"] + pd.Timedelta(minutes=k)).tz_convert("America/New_York").strftime("%H:%M")
               for k in range(1, TF_MIN[v["tf"]] + 1)}        # decision times (M1 closes) inside the last candle
    sig_now = [(br, s) for br in ("LEVELS", "TREND", "SWARM") if br in rec for s in rec[br]["signals"]
               if s["time_ny"] in in_last]
    verdict = "SIGNAL" if sig_now else "NO_TRADE"
    for br in ("LEVELS", "TREND", "SWARM"):     # earlier signals in the range: top 3 factors only (keeps it ≈ 30-40 KB)
        for s in rec.get(br, {}).get("signals", []):
            if s["time_ny"] not in in_last and s.get("top"):
                s["top"] = s["top"][:3]
    resp = {
        "schema": SCHEMA, "chart_analysis_id": req["chart_analysis_id"], "symbol": "XAUUSD", "timeframe": v["tf"],
        "label": "demo / forward test", "disclaimer": DISCLAIMER,
        "alignment": a,
        "verdict": verdict,
        "verdict_rule": ("SIGNAL = a TRIAD brain opened a signal inside the last candle; otherwise NO_TRADE. "
                         "On NO_TRADE the text must not suggest an entry."),
        "signals_now": [{"brain": br, **s} for br, s in sig_now],
        "open_positions": open_positions,          # VPS: TRIAD's open GOLD positions by magic (read-only); null offline
        "context": snap["context"],
        "conditions": [{**sc, "kind": "triad_trigger_condition"} for sc in snap["scenarios"]],
        "conditions_note": ("TRIAD's own trigger rules (a 1-minute CLOSE through a level), with the score it would give "
                            "if that happened now. A description of the engine, not an entry suggestion."),
        "range": {"start_utc": v["t_start"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "end_utc": last_close.strftime("%Y-%m-%dT%H:%M:%SZ"), "minutes": v["span_min"],
                  "brains": {br: rec[br] for br in ("LEVELS", "TREND", "SWARM") if br in rec}},
        "latency_ms": None,
    }
    resp["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    return resp


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("request")
    ap.add_argument("--out")
    a = ap.parse_args()
    import triad_why as TW
    from tsr import calendar as cal_mod
    req = json.load(open(a.request, encoding="utf-8"))
    v = validate(req)
    bars = TW.bars_until(v["t_end"] - pd.Timedelta(minutes=1), use_mt5=False)
    arts = {br: TW._load(br) for br in ("LEVELS", "TREND", "SWARM") if TW.MODELS[br].exists()}
    try:
        res = build(req, bars, cal_mod.load_all(), arts)
    except ExplainError as e:
        res = {"schema": SCHEMA, "chart_analysis_id": req.get("chart_analysis_id"), "error": e.code, "message": e.message,
               "http": e.http}
    txt = json.dumps(res, ensure_ascii=False, indent=1, default=str)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
