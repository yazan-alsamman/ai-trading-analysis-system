"""``POST /v1/evaluate`` for the ``gold_levels`` profile (P7 F1; contract 0.3.0, section 14).

The five gold level strategies and ROUND (``app.live.gold_levels``, checked against the research
trades in ``docs/phase7/gold_levels_check.md``), served every 5 minutes.

**Bars.** The request's ``5m`` bars give the 5m frame (with their spreads, as the EA and the cost
cap read them). Its ``1h`` bars give the 1h frame, and the 4h and trading-day (17:00-17:00 New
York) frames with the importer's aggregation (``app.data.aggregate``), so their buckets are the
research store's. The backend's 4h bars sit on UTC boundaries, the research's on the New York
clock, and D (0.75 x ATR(14, 4h)) depends on them. The request's 4h and 1d bars are not read.

**The answer** follows the contract's rule (``EvaluateResponse``, point 10) as its 0.3.0 example
does:

- ``new_setups`` holds every setup of the day in its current state;
- ``transitions`` holds each one's full history, which the backend dedupes by
  ``(setup_id, to, at)``.

The history:

- ``DEVELOPING -> ARMED`` at 02:00 New York (``level_armed``).
- At the fill:
  - ``ARMED -> ARMED`` ``sl_moved`` with the stop of the trade (D at the fill; the ARMED setup
    carried D at 02:00);
  - then ``ARMED -> ACTIVE`` (``entry_filled``).
- ``ACTIVE -> ACTIVE`` ``sl_moved`` for each move of M8.
- Then the end:
  - ``ACTIVE -> CLOSED`` (``stop``, ``trailing_stop`` or ``time``, with ``realized_r``);
  - or ``ARMED -> EXPIRED`` (``level_not_touched``, 16:00);
  - or ``ARMED -> INVALIDATED`` (``cost_cap``, ``strategy_busy``).

An echoed setup of an earlier day (the backend missed its last bars) is re-derived on its own
day's frames. One the engine no longer produces is ``INVALIDATED`` (``not_reproduced``).

There is no model (``probability``, ``ev_r``, ``grade`` null). The day's volatility outlook is
served by the ``intraday`` answers (the backend keeps the first of each day), so this answer
carries none. The same request always gives the same answer."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

from app.catalog import registry
from app.config import instruments, profiles
from app.contract import (
    FINAL_STATES,
    Abstention,
    EvaluateRequest,
    EvaluateStatus,
    Setup,
    SetupState,
    Transition,
)
from app.data.aggregate import aggregate
from app.live import gold_levels as lv
from app.live.frames import DataQualityError, LiveFrames, bars_frame, longest_gap_minutes
from app.research import gold_lab as gl

PROFILE = "gold_levels"
INSTRUMENT = "XAUUSD"
FIVE = pd.Timedelta(minutes=5)
HOUR = pd.Timedelta(hours=1)
LATE = 16 * 60 + 55  # an earlier day is re-derived on its frames as of 16:55 New York


def versions() -> dict[str, Any]:
    from app.live.evaluate import SERVICE_VERSION, _digest

    reg = {k: e.version for k, e in registry().items()}
    costs = {"commission": gl.COMMISSION, "sl_slip": gl.SL_SLIP, "spread": "5m bar mean"}
    return {
        "strategy": f"gold-levels-{_digest(reg)}",
        "model": None,
        "features": "none",
        "costs": f"costs-{_digest(costs)}",
        "service": SERVICE_VERSION,
    }


def frames(req: EvaluateRequest) -> LiveFrames:
    """The research frames (5m, 1h, 4h, D1 with the day in progress) from the request's 5m and 1h
    bars, after the data-quality checks."""
    prof, inst = profiles()[PROFILE], instruments()[INSTRUMENT]
    for tf in ("5m", "1h"):
        if tf not in req.bars:
            raise DataQualityError("missing_timeframe", {"timeframe": tf})
    as_of = pd.Timestamp(req.bar_close_ts).tz_convert("UTC").as_unit("ns")
    m5, h1 = bars_frame(req, "5m"), bars_frame(req, "1h")
    for tf, b, step in (("5m", m5, FIVE), ("1h", h1, HOUR)):
        off = b["ts_utc"] != b["ts_utc"].dt.floor(step)
        if off.any():
            first = b["ts_utc"][off].iloc[0].isoformat()
            raise DataQualityError("misaligned_bars", {"timeframe": tf, "first_off_grid": first})
    if m5["spread"].isna().any():
        n = int(m5["spread"].isna().sum())
        raise DataQualityError("missing_spread", {"timeframe": "5m", "bars_without_spread": n})
    cutoff = as_of - pd.Timedelta(hours=prof.gap_window_hours)
    k = max(int(m5["ts_utc"].searchsorted(cutoff)) - 1, 0)
    gap = longest_gap_minutes(m5["ts_utc"].iloc[k:].reset_index(drop=True), inst, FIVE)
    if gap > prof.max_gap_minutes:
        raise DataQualityError(
            "gap", {"longest_gap_minutes": gap, "max_gap_minutes": prof.max_gap_minutes}
        )
    first_h = h1["ts_utc"].iloc[0]
    out = {"5m": aggregate(m5, "5m", FIVE, as_of)}
    for tf in ("1h", "4h", "D1"):
        f = aggregate(h1, tf, HOUR, as_of)
        out[tf] = f[f["ts_utc"] >= first_h].reset_index(drop=True)  # whole buckets only
    days = len(out["D1"])
    if days < prof.history_trading_days:
        raise DataQualityError(
            "insufficient_history",
            {"complete_trading_days": days, "required": prof.history_trading_days},
        )
    out["D1"] = lv.with_current_day(out["D1"], out["5m"])
    return LiveFrames(out, as_of)


def cut(fr: dict[str, pd.DataFrame], t: pd.Timestamp) -> dict[str, pd.DataFrame]:
    """The frames as they were at ``t`` (an earlier day's end)."""
    out = {tf: f[f["close_utc"] <= t].reset_index(drop=True) for tf, f in fr.items()}
    closed = out["D1"][out["D1"]["close_utc"] <= t].reset_index(drop=True)
    out["D1"] = lv.with_current_day(closed, out["5m"])
    return out


def _day_of(setup_id: str) -> int | None:
    tail = setup_id.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() and len(tail) == 8 else None


def history(sid: str, ls: lv.LevelSetup, tick: float) -> list[Transition]:
    """Every state change of a setup from DEVELOPING, as the contract's 0.3.0 example."""
    out: list[Transition] = []

    def add(frm: str, to: str, at: pd.Timestamp, reason: str, **kw: Any) -> None:
        out.append(Transition(setup_id=sid, from_=SetupState(frm), to=SetupState(to),
                              at=at.to_pydatetime(), reason=reason, **kw))  # fmt: skip

    state = "ARMED"
    add("DEVELOPING", "ARMED", ls.path[0].at, "level_armed")
    for p in ls.path[1:]:
        if p.state == "ACTIVE":
            add("ARMED", "ARMED", p.at, "sl_moved", sl=lv.round_to(p.sl, tick))
            add("ARMED", "ACTIVE", p.at, "entry_filled")
            state = "ACTIVE"
        elif p.state == "SL_MOVED":
            add("ACTIVE", "ACTIVE", p.at, "sl_moved", sl=lv.round_to(p.sl, tick))
        elif p.state == "CLOSED":
            add("ACTIVE", "CLOSED", p.at, p.reason, realized_r=p.realized_r, exit_reason=p.reason)
        elif p.state == "EXPIRED":
            add(state, "EXPIRED", p.at, p.reason or "level_not_touched")
        elif p.state == "INVALIDATED":
            add(state, "INVALIDATED", p.at, p.reason)
    return out


def evaluate(req: EvaluateRequest):  # -> LiveEvaluateResponse (imported late: no cycle)
    from app.live.evaluate import LiveEvaluateResponse, LiveVersions, UnknownInput

    if req.instrument != INSTRUMENT:
        raise UnknownInput("instrument", req.instrument, [INSTRUMENT])
    ver = LiveVersions.model_validate(versions())
    try:
        live = frames(req)
    except DataQualityError as e:
        return LiveEvaluateResponse(
            request_id=req.request_id,
            status=EvaluateStatus.data_quality_failed,
            versions=ver,
            abstentions=[Abstention(reason=e.reason, detail=e.detail)],
        )
    tick = req.instrument_spec.tick_size
    as_of = live.as_of
    found = {lv.setup_id(INSTRUMENT, PROFILE, s): s for s in lv.scan_day(live.frames, as_of)}
    today = lv.ny_day(as_of)
    echoed = {s.setup_id: s for s in req.open_setups if s.state not in FINAL_STATES}
    past = sorted({d for sid in echoed if (d := _day_of(sid)) and d < today})
    for d in past:  # an echoed setup of an earlier day: re-derived on that day's frames
        t = lv.at_ny(d, LATE)
        for s in lv.scan_day(cut(live.frames, t), t):
            found.setdefault(lv.setup_id(INSTRUMENT, PROFILE, s), s)

    new_setups, transitions = [], []
    for sid, s in sorted(found.items(), key=lambda kv: (kv[1].path[0].at, kv[0])):
        if lv.ny_day(s.path[0].at) == today or sid in echoed:
            new_setups.append(Setup.model_validate(lv.payload(s, INSTRUMENT, PROFILE, tick)))
            transitions += history(sid, s, tick)
    for sid, old in sorted(echoed.items()):
        if sid not in found:
            transitions.append(Transition(setup_id=sid, from_=old.state,
                                          to=SetupState.INVALIDATED, at=as_of.to_pydatetime(),
                                          reason="not_reproduced"))  # fmt: skip
    order = {id(t): n for n, t in enumerate(transitions)}
    transitions.sort(key=lambda t: (t.at, t.setup_id, order[id(t)]))
    abstentions = [] if new_setups else [Abstention(reason="outside_window")]
    return LiveEvaluateResponse(
        request_id=req.request_id,
        status=EvaluateStatus.ok,
        versions=ver,
        new_setups=new_setups,
        transitions=transitions,
        abstentions=abstentions,
    )


def response_json(resp: Any) -> str:
    """The answer as the service sends it (tests compare runs byte for byte)."""
    return json.dumps(resp.model_dump(mode="json", by_alias=True), sort_keys=True)
