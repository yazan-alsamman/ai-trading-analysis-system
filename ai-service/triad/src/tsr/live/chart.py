"""Chart snapshot for ANY moment, even with no TRIAD trade (`triad-chart/0.1`, docs/WHY_SHAP.md §7).

The image model reads only symbol + time from the user's screenshot; everything below comes from TRIAD's own M1 bars and
models, so the LLM gets numbers TRIAD really uses, not levels guessed from pixels:

  context    price vs every LEVELS level (distance in $ and H1 ATRs, broken today or not), trend / momentum state,
             volatility (ATRs, today's range used, the daily brief's expected range), next USD high-impact release
  scenarios  for the nearest levels above and below: "a 1-minute close above X makes a LEVELS / TREND level-break
             candidate"; what-if score + SHAP if that close happened now (an ESTIMATE: the market will have moved by then)
  recent     the brains' signals and best rejected candidates (near misses) in the last N minutes, with SHAP

Advisory text for an LLM only; nothing here is used for trading.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import intra5
from ..engine.features import add_range_arrays, context_features
from ..features import LEVEL_COLS, context_arrays, event_features, next_news_utc
from ..levels import build_levels
from ..pipeline import GROUP_CODE
from ..setups import LEVEL_GROUPS, level_events
from . import why as W

SCHEMA = "triad-chart/0.1"
LEVEL_NAME = {"pdh": "previous day high", "pdl": "previous day low", "pwh": "previous week high",
              "pwl": "previous week low", "ash": "Asia session high", "asl": "Asia session low",
              "h4h": "previous 4-hour block high", "h4l": "previous 4-hour block low",
              "rnd_up": "round number above ($25 step)", "rnd_dn": "round number below ($25 step)"}
GROUP_OF = {c: g for g, cols in LEVEL_GROUPS.items() for c in cols}
WHATIF_PUSH = 0.5                       # what-if close = level ± 0.5 × M1 ATR (a typical clean close-through)
BREAK_WINDOW = (30, 22 * 60)            # LEVELS only takes breaks 18:30 → 16:00 NY (minutes since the 18:00 reopen)


def _r(x, n=2):
    x = float(x)
    return round(x, n) if np.isfinite(x) else None


def session_name(mins: int) -> str:
    if mins < 8 * 60:
        return "Asia (18:00-02:00 NY)"
    if mins < 14 * 60 + 30:
        return "London (02:00-08:30 NY)"
    if mins < 23 * 60:
        return "New York (08:30-17:00 NY)"
    return "daily break (17:00-18:00 NY)"


def _broken_today(bars, lv, i):
    """{(level_col, 'up'|'down')} first close-throughs already done today (LEVELS takes only the first)."""
    ev = level_events(bars.iloc[: i + 1], lv.iloc[: i + 1], min_mins=0, max_mins=24 * 60)
    ev = ev[ev.kind.str.startswith("break") & (ev.day == lv["day"].iloc[i])]
    return {(r.level_col, "up" if r.kind == "break_up" else "down", round(float(r.level), 2)) for r in ev.itertuples()}


def _whatif_row(a: dict, i: int, level: float, side: int) -> dict:
    """One-bar copy of the context arrays at i, with the close moved just through `level` (open = the current close)."""
    b = {k: np.asarray(v[i:i + 1]).copy() for k, v in a.items()}
    c0 = float(b["close"][0])
    am1 = float(b["atr_m1"][0]) if np.isfinite(b["atr_m1"][0]) else 0.1
    c1 = level + side * WHATIF_PUSH * am1
    b["open"][0] = c0
    b["close"][0] = c1
    b["high"][0] = max(c0, c1)
    b["low"][0] = min(c0, c1)
    b["day_high"][0] = max(float(b["day_high"][0]), c1)
    b["day_low"][0] = min(float(b["day_low"][0]), c1)
    return b


def context(bars: pd.DataFrame, cal: pd.DataFrame, lv, a, i: int, vol_art: dict | None = None) -> dict:
    c = float(a["close"][i])
    ah1, ad1 = float(a["atr_h1"][i]), float(a["atr_d1"][i])
    ts = bars.index[i]
    ny = (ts + pd.Timedelta(minutes=1)).tz_convert("America/New_York")
    up = context_features(a, np.array([i]), np.array([1])).iloc[0]      # buy-relative: > 0 = bullish
    broken = _broken_today(bars, lv, i)
    levels = []
    for col in LEVEL_COLS:
        L = float(a[col][i])
        if not np.isfinite(L):
            continue
        d = L - c
        levels.append({"level": col, "name": LEVEL_NAME[col], "price": _r(L), "where": "above" if d > 0 else "below",
                       "distance_usd": _r(d), "distance_h1_atr": _r(d / ah1),
                       "broken_up_today": any(k[0] == col and k[1] == "up" and abs(k[2] - L) < 1e-6 for k in broken),
                       "broken_down_today": any(k[0] == col and k[1] == "down" and abs(k[2] - L) < 1e-6 for k in broken)})
    levels.sort(key=lambda x: abs(x["distance_usd"]))
    nxt = next_news_utc(cal, pd.DatetimeIndex([ts + pd.Timedelta(minutes=1)]))[0]
    news = None
    if pd.notna(nxt):
        ev = cal[(cal.currency == "USD") & (cal.importance >= 3) & (cal.ts.dt.tz_convert("UTC") == nxt)]
        news = {"utc": nxt.strftime("%Y-%m-%dT%H:%MZ"), "in_minutes": int((nxt - ts).total_seconds() // 60) - 1,
                "events": sorted(set(ev.event.astype(str)))[:4]}
    out = {
        "price": _r(c), "time_ny": ny.strftime("%Y-%m-%d %H:%M"), "session": session_name(int(a["mins"][i])),
        "volatility": {"atr_h1_usd": _r(ah1), "atr_d1_usd": _r(ad1), "vol_regime": _r(a["vol_regime"][i]),
                       "today_range_usd": _r(a["day_high"][i] - a["day_low"][i]),
                       "today_range_vs_atr_d1": _r(up.day_range_rel)},
        "trend": {"vs_h1_ema50_in_h1_atr": _r(up.trend_h1), "vs_h4_ema20_in_d1_atr": _r(up.trend_h4),
                  "h4_ema20_slope_in_h1_atr": _r(up.slope_h4), "move_today_in_d1_atr": _r(up.day_move),
                  "yesterday_move_in_d1_atr": _r(up.prev_day_ret),
                  "mom_15m_h1_atr": _r(up.mom_15), "mom_60m_h1_atr": _r(up.mom_60), "mom_4h_h1_atr": _r(up.mom_240),
                  "position_in_yesterday_range": _r(up.pos_in_prev_day),
                  "note": "all signed for a BUY: > 0 = price above the average / rising"},
        "levels": levels,
        "next_usd_high_impact": news,
    }
    if vol_art is not None:
        out["volatility"]["expected_today"] = _expected_range(bars, cal, lv, a, i, vol_art)
    return out


def _expected_range(bars, cal, lv, a, i, vol) -> dict | None:
    """LEVELS' daily brief (ridge on the 01:59 NY decision bar); None before 01:59 NY."""
    try:
        from ..daily import build_daily
        D = build_daily(bars.iloc[: i + 1], lv.iloc[: i + 1], {k: v[: i + 1] for k, v in a.items()}, cal,
                        require_exit=False)
        row = D[D.day == lv["day"].iloc[i]]
        if row.empty:
            return None
        Xv = row[vol["features"]].astype(float).fillna(vol["median"])
        pred = float(vol["ridge"].predict((Xv - vol["mean"]) / vol["std"])[0])
        b = int(np.searchsorted(vol["cuts"], pred))
        atr_d1 = float(row.atr_d1.iloc[0])
        return {"label": vol["labels"][b], "expected_range_usd": _r(np.exp(pred) * atr_d1),
                "typical_range_usd": _r(vol["typical_range_atr"][b] * atr_d1)}
    except Exception:  # noqa: BLE001
        return None


def _top4(w):
    w = W.top_only(w)
    return {**w, "factors": w["factors"][:4]} if w and "factors" in w else w


def scenarios(bars, lv, a, i: int, levels_art: dict | None, trend_art: dict | None, per_side: int = 2) -> list[dict]:
    """Nearest `per_side` live levels above and below (levels already broken that way today are listed, max 2 a side,
    and skipped): what a 1-minute close through them would make, scored as if it happened now."""
    c = float(a["close"][i])
    mins = int(a["mins"][i])
    broken = _broken_today(bars, lv, i)
    breaks_today = len({k for k in broken})
    cand = []
    for col in LEVEL_COLS:
        L = float(a[col][i])
        if np.isfinite(L) and L != c:
            cand.append((abs(L - c), col, L, 1 if L > c else -1))
    out = []
    for where in (1, -1):
        n_ok = n_broken = 0
        for _, col, L, side in sorted([x for x in cand if x[3] == where]):
            if n_ok >= per_side:
                break
            dir_ = "up" if side > 0 else "down"
            if (col, dir_, round(L, 2)) in broken:   # shown (max 2 a side) but the search goes on to a live level
                n_broken += 1
                if n_broken > 2:
                    continue
            else:
                n_ok += 1
            sc = {"if": f"a 1-minute candle CLOSES {'above' if side > 0 else 'below'} {L:.2f}",
                  "level": col, "level_name": LEVEL_NAME[col], "level_price": _r(L), "side": "buy" if side > 0 else "sell",
                  "distance_usd": _r(L - c)}
            if (col, dir_, round(L, 2)) in broken:
                sc["status"] = "already broken this way today: LEVELS takes only the first close-through, no new candidate"
                out.append(sc)
                continue
            if not (BREAK_WINDOW[0] <= mins < BREAK_WINDOW[1]):
                sc["status"] = "outside the LEVELS break window (18:30-16:00 NY): no candidate now"
                out.append(sc)
                continue
            sc["status"] = "would be a level-break candidate"
            b = _whatif_row(a, i, L, side)
            if levels_art is not None:
                v = levels_art["v12"]
                X = event_features(b, np.array([0]), np.array([side]), np.array([L]),
                                   np.array([GROUP_CODE[GROUP_OF[col]]]), np.array([breaks_today]))[v["features"]]
                p = float(v["model"].predict_proba(X)[:, 1][0])
                sc["levels"] = {"what_if_score": _r(p, 4), "threshold": _r(v["thr5"], 4), "would_pass": p >= v["thr5"],
                                "why": _top4(W.why_levels(v["model"], X, 0, p, v["thr5"]))}
            if trend_art is not None:
                ctx = context_features(b, np.array([0]), np.array([side]))
                X5 = pd.DataFrame({"ctype": [1], "lgroup": [intra5.GC.get(GROUP_OF[col], -1)], "bbefore": [breaks_today],
                                   "side": [side], "with_trigger": [1]})
                X5 = pd.concat([X5, ctx[intra5.CTX].reset_index(drop=True)], axis=1)[intra5.FEAT]
                models = trend_art.get("models", trend_art.get("model"))
                s5 = float(intra5.predict(models, X5)[0])
                sc["trend"] = {"what_if_score": _r(s5, 4), "threshold": _r(trend_art["thr"], 4),
                               "would_pass": s5 >= trend_art["thr"],
                               "why": _top4(W.why_trend(models, X5, s5, trend_art["thr"], trend_art.get("month")))}
            out.append(sc)
    return out


def snapshot(bars: pd.DataFrame, cal: pd.DataFrame, levels_art=None, trend_art=None, recent: dict | None = None) -> dict:
    """Snapshot at the last bar of `bars` (its close = the moment)."""
    lv = build_levels(bars, round_step=25.0)
    a = add_range_arrays(context_arrays(bars, lv), bars)
    i = len(bars) - 1
    t = bars.index[i]
    return {"schema": SCHEMA, "symbol": "XAUUSD", "moment_utc": (t + pd.Timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "label": "demo / forward test",
            "context": context(bars, cal, lv, a, i, levels_art.get("vol") if levels_art else None),
            "scenarios": scenarios(bars, lv, a, i, levels_art, trend_art),
            "scenario_note": ("what_if_score = the brain's score if that close happened NOW; when it really happens the "
                              "momentum, volatility and time inputs will differ, so it is an estimate, not a promise"),
            "recent": recent or {}}
