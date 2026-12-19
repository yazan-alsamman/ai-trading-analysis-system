"""Explain ANY minute: what each TRIAD brain saw at that M1 close, its score vs its threshold, and the SHAP factors.

Signals already carry their `why` in the backend `signal` event (src/tsr/live/why.py). This tool is for every other moment
("why was there no trade at 14:05?") and for checking a signal by hand. Output = the `triad-moment/0.1` JSON of
docs/WHY_SHAP.md, ready to be the LLM's input.

usage:
  python scripts/triad_why.py --at "2026-12-01 14:02"                 # UTC minute (bar open), all brains, from parquet
  python scripts/triad_why.py --at "2026-12-01 09:02" --tz America/New_York --brain TREND
  python scripts/triad_why.py --at "2026-12-01 14:02" --mt5            # bars from the MT5 terminal (VPS)
  python scripts/triad_why.py --at "2026-12-01 14:02" --chart        # chart snapshot: levels, trend, scenarios, recent
  add --out file.json to save it
Model = the one live for that month (models/intra5_live.pkl, models/intraf_live.pkl, models/live_gold.pkl); a minute from
an older month is explained with the current model and says so (`model_month` ≠ the moment's month).
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config, intra5, intraf
from tsr.data import load_bars
from tsr.features import context_arrays, event_features
from tsr.levels import build_levels
from tsr.live import why as W
from tsr.pipeline import GROUP_CODE
from tsr.setups import level_events

MODELS = {"LEVELS": config.ROOT / "models" / "live_gold.pkl", "TREND": config.ROOT / "models" / "intra5_live.pkl",
          "SWARM": config.ROOT / "models" / "intraf_live.pkl"}
DAYS = 130                                   # same warm-up as the live services (daily ATR EWM, arm F parity)


def bars_until(at: pd.Timestamp, use_mt5: bool) -> pd.DataFrame:
    if use_mt5:
        from tsr.live.feed import MT5Feed
        b = MT5Feed(days=DAYS).bars
    else:
        b = load_bars("XAUUSD", start=str((at - pd.Timedelta(days=DAYS)).tz_convert(None)), allow_lockbox=True)
    b = b[b.index <= at]
    if b.empty or b.index[-1] != at:
        raise SystemExit(f"no M1 bar at {at} (market closed, or outside the bar data)")
    return b


def _load(brain: str, path=None):
    with open(path or MODELS[brain], "rb") as f:
        return pickle.load(f)


def levels(bars: pd.DataFrame, art: dict) -> dict:
    v = art["v12"]
    lv = build_levels(bars, round_step=25.0)
    arr = context_arrays(bars, lv)
    i_at = len(bars) - 1
    ev = level_events(bars, lv)
    ev = ev[ev.kind.str.startswith("break")].sort_values("i").reset_index(drop=True)
    ev["breaks_before"] = ev.groupby("day").cumcount()
    ev = ev[ev.i == i_at].reset_index(drop=True)
    out = {"brain": "LEVELS", "model_month": art.get("train_end"), "threshold": v["thr5"], "candidates": []}
    if ev.empty:
        out["status"] = "no candidate: no previous-day / week / Asia / H4 / round level was broken at this close"
        return out
    side = np.where(ev.kind == "break_up", 1, -1)
    X = event_features(arr, ev.i.to_numpy(), side, ev.level.to_numpy(), ev.group.map(GROUP_CODE).to_numpy(),
                       ev.breaks_before.to_numpy())[v["features"]]
    p = v["model"].predict_proba(X)[:, 1]
    C = W.contributions(v["model"], X)
    for k in range(len(ev)):
        out["candidates"].append({"side": "buy" if side[k] > 0 else "sell", "level": float(ev.level[k]),
                                  "level_name": ev.level_col[k], "score": float(p[k]),
                                  "passes": bool(p[k] >= v["thr5"]),
                                  "why": W.why_levels(v["model"], X, k, float(p[k]), v["thr5"], contrib=C)})
    out["status"] = "signal" if any(c["passes"] for c in out["candidates"]) else "below threshold"
    return out


def trend(bars: pd.DataFrame, cal, art: dict) -> dict:
    i_at = len(bars) - 1
    b = intra5.base(bars)
    Cn = intra5.candidates(bars, b, start_i=i_at)
    Cn = Cn[Cn.i == i_at]
    out = {"brain": "TREND", "model_month": art["month"], "threshold": art["thr"], "candidates": []}
    if Cn.empty:
        out["status"] = ("no candidate: neither a pullback in a trend (60-min move ≥ 0.3 H1 ATR, 15-min with it, 5-min "
                         "against) nor a level break at this close")
        return out
    R = intra5.rows(bars, b, Cn, cal)
    models = art.get("models", art.get("model"))
    R["score"] = intra5.predict(models, R[intra5.FEAT])
    for k in R.index:
        out["candidates"].append({"side": "buy" if R.at[k, "side"] > 0 else "sell",
                                  "type": W.CTYPE.get(int(R.at[k, "ctype"])), "score": float(R.at[k, "score"]),
                                  "passes": bool(R.at[k, "score"] >= art["thr"]),
                                  "why": W.why_trend(models, R.loc[[k], intra5.FEAT], float(R.at[k, "score"]),
                                                     art["thr"], art["month"])})
    out["status"] = "signal" if any(c["passes"] for c in out["candidates"]) else "below threshold"
    return out


def swarm(bars: pd.DataFrame, cal, art: dict) -> dict:
    i_at = len(bars) - 1
    b = intra5.base(bars)
    F = intraf.families(bars, b, start_i=i_at)
    F = F[F.i == i_at]
    out = {"brain": "SWARM", "model_month": art["month"], "threshold": art["thr"], "candidates": []}
    if F.empty:
        out["status"] = "no candidate: none of the six families (" + ", ".join(intraf.FAMS) + ") fired at this close"
        return out
    R = intraf.rows(bars, b, F, cal)
    try:
        M = intraf.old_moments(bars, config.DATA / "live" / "oldsig_why")
        out["consensus"] = "computed"
    except Exception as e:  # noqa: BLE001 — the old project only runs on the Windows machines
        M = pd.DataFrame({"group": pd.Series(dtype=str), "dir": pd.Series(dtype=float),
                          "time_utc": pd.Series(dtype="datetime64[ns, UTC]")})
        out["consensus"] = f"unavailable ({type(e).__name__}); old-strategy counts set to 0, scores may differ from live"
    R = intraf.add_consensus(R, M)
    for _, r in R.iterrows():
        if not r.allowed:
            out["candidates"].append({"side": "buy" if r.side > 0 else "sell", "passes": False,
                                      "blocked": "news release within 5 min" if r.news_block else
                                                 f"$15 stop is only {r.stop_atr:.2f} H1 ATR (< {intraf.SKIP_STOP_ATR})"})
    for fam in intraf.FAMS:
        X = intraf.family_rows(R[R.allowed], F, fam)
        for k in X.index:
            sc = float(intraf.predict(art["models"][fam], X.loc[[k]])[0])
            out["candidates"].append({"side": "buy" if X.at[k, "side"] > 0 else "sell", "family": fam, "score": sc,
                                      "passes": bool(sc >= art["thr"]),
                                      "why": W.why_swarm(art["models"][fam], X.loc[[k], intraf.FEAT], fam, sc,
                                                         art["thr"], art["month"])})
    out["status"] = "signal" if any(c["passes"] for c in out["candidates"]) else "below threshold or blocked"
    return out


def moment(at: pd.Timestamp, brains: list[str], use_mt5: bool = False, model_paths: dict | None = None,
           bars: pd.DataFrame | None = None, cal=None) -> dict:
    bars = bars_until(at, use_mt5) if bars is None else bars[bars.index <= at]
    cal = cal_mod.load_all() if cal is None else cal
    mp = model_paths or {}
    out = {"schema": "triad-moment/0.1", "moment_utc": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "decision_utc": (at + pd.Timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "price_close": float(bars.close.iloc[-1]), "label": "demo / forward test", "brains": []}
    for br in brains:
        art = _load(br, mp.get(br))
        out["brains"].append(levels(bars, art) if br == "LEVELS" else trend(bars, cal, art) if br == "TREND"
                             else swarm(bars, cal, art))
    return out


def _script(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, config.ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _short(w: dict | None, n: int = 3) -> list | None:
    if not w or "factors" not in w:
        return None
    return [{"feature": f["feature"], "meaning": f.get("meaning"), "meaning_ar": f.get("meaning_ar"),
             "value": f.get("value_text", f["value"]), "shap": f["shap"], "effect": f["effect"]} for f in w["factors"][:n]]


def recent(bars: pd.DataFrame, cal, arts: dict, minutes: int = 120, mom_fn=None, keep_near: int = 5,
           n_top_signal: int = 3) -> dict:
    """Signals and near misses of each brain in the last `minutes` (same code as the live services)."""
    from tsr.live.engine import SignalEngine
    t_end = bars.index[-1]
    pos = np.flatnonzero(bars.index > t_end - pd.Timedelta(minutes=minutes))
    ny = lambda t: pd.Timestamp(t).tz_convert("America/New_York").strftime("%H:%M")   # noqa: E731
    out = {"window_minutes": minutes}
    if "LEVELS" in arts:
        eng = SignalEngine.__new__(SignalEngine)
        eng.art, eng.cal, eng.round_step, eng.near = arts["LEVELS"], cal, 25.0, []
        sigs, _ = eng.evaluate(bars, bars.index[pos[0]] - pd.Timedelta(minutes=1))
        out["LEVELS"] = {"signals": [{"time_ny": ny(s.ts), "book": s.book, "side": "buy" if s.side > 0 else "sell",
                                      "score": round(s.info.get("score", float("nan")), 4),
                                      "threshold": round(arts["LEVELS"]["v12"]["thr5"], 4), "top": _short(s.why, n_top_signal)}
                                     for s in sigs if s.book == "V12"],
                         "near_misses": [{"time_ny": ny(t), "side": d["side"], "score": d["score"], "gap": d["gap"],
                                          "level": d["detail"].get("level_name"), "top": _short(d["why"])}
                                         for t, d in eng.near]}
    if "TREND" in arts:
        near = []
        S = _script("run_intra5").signals_at(bars, pos, cal, arts["TREND"], near=near)
        out["TREND"] = {"signals": [{"time_ny": ny(r.sig_close), "side": "buy" if r.side > 0 else "sell",
                                     "score": round(r.score, 4), "threshold": round(arts["TREND"]["thr"], 4),
                                     "top": _short(r.why, n_top_signal)} for r in S.itertuples()],
                        "near_misses": [{"time_ny": ny(t), "side": d["side"], "score": d["score"], "gap": d["gap"],
                                         "top": _short(d["why"])} for t, d in near]}
    if "SWARM" in arts:
        near = []
        rif = _script("run_intraf")
        S = rif.signals_at(bars, pos, cal, arts["SWARM"], mom_fn=mom_fn, near=near)
        out["SWARM"] = {"signals": [{"time_ny": ny(r.sig_close), "side": "buy" if r.side > 0 else "sell",
                                     "family": r.family, "score": round(r.score, 4), "threshold": round(arts["SWARM"]["thr"], 4),
                                     "top": _short(r.why, n_top_signal)}
                                    for r in S.itertuples()],
                        "near_misses": [{"time_ny": ny(t), "side": d["side"], "score": d["score"], "gap": d["gap"],
                                         "reason": d["reason"], "family": d["detail"].get("family"), "top": _short(d["why"])}
                                        for t, d in near]}
    for br in ("LEVELS", "TREND", "SWARM"):     # keep the LLM input short: the `keep_near` closest near misses per brain
        if br in out:
            nm = [x for x in out[br]["near_misses"] if x["gap"] is not None]
            out[br]["summary"] = {"signals": len(out[br]["signals"]), "candidate_minutes_without_signal":
                                  len(out[br]["near_misses"]),
                                  "blocked_minutes": len(out[br]["near_misses"]) - len(nm),
                                  "closest_gap": max((x["gap"] for x in nm), default=None)}
            out[br]["near_misses"] = sorted(nm, key=lambda x: -x["gap"])[:keep_near]
    return out


def chart(at: pd.Timestamp, use_mt5: bool = False, model_paths: dict | None = None, bars=None, cal=None,
          recent_minutes: int = 120, mom_fn=None) -> dict:
    from tsr.live import chart as CH
    bars = bars_until(at, use_mt5) if bars is None else bars[bars.index <= at]
    cal = cal_mod.load_all() if cal is None else cal
    mp = model_paths or {}
    from pathlib import Path
    arts = {br: _load(br, mp.get(br)) for br in ("LEVELS", "TREND", "SWARM") if Path(mp.get(br) or MODELS[br]).exists()}
    if mom_fn is None and "SWARM" in arts:
        def mom_fn(b):
            try:
                return intraf.old_moments(b, config.DATA / "live" / "oldsig_why")
            except Exception:  # noqa: BLE001
                return pd.DataFrame({"group": pd.Series(dtype=str), "dir": pd.Series(dtype=float),
                                     "time_utc": pd.Series(dtype="datetime64[ns, UTC]")})
    rec = recent(bars, cal, arts, recent_minutes, mom_fn) if recent_minutes else {}
    return CH.snapshot(bars, cal, arts.get("LEVELS"), arts.get("TREND"), rec)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--at", required=True, help="the M1 bar (open time), e.g. '2026-12-01 14:02'")
    ap.add_argument("--tz", default="UTC", help="time zone of --at (default UTC), e.g. America/New_York")
    ap.add_argument("--brain", default="all", choices=["all", "LEVELS", "TREND", "SWARM"])
    ap.add_argument("--mt5", action="store_true", help="read bars from the MT5 terminal instead of the parquet files")
    ap.add_argument("--chart", action="store_true", help="chart snapshot (levels, trend, scenarios, recent) instead")
    ap.add_argument("--recent-min", type=int, default=120, help="--chart: minutes of recent signals / near misses")
    ap.add_argument("--out")
    a = ap.parse_args()
    at = pd.Timestamp(a.at).tz_localize(a.tz).tz_convert("UTC").floor("min")
    res = (chart(at, a.mt5, recent_minutes=a.recent_min) if a.chart else
           moment(at, ["LEVELS", "TREND", "SWARM"] if a.brain == "all" else [a.brain], a.mt5))
    txt = json.dumps(res, ensure_ascii=False, indent=1, default=str)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
