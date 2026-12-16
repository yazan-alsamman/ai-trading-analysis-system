"""``POST /v1/trade/check``: four checks of a trade the user is about to open.

1. **cost** (story 1): ``(spread + commission + stop slippage) / |entry - sl|`` in R. The
   research's net results are decided by this ratio (``lab/results/five_markets.md``).
2. **range** (story 2): the distance to ``tp`` against the day's expected range of gold
   (``vol-m3-15m-v1``, ``docs/vol/SERVING.md``). The range is the whole 02:00-16:45 New York
   window's, high to low, so a target inside it can still be missed: it only flags targets the
   day rarely covers.
6. **size** (story 6): the lots of ``/v1/size``'s arithmetic (``app.scoring.lots``) with the
   check's own cost in the risk, and what the minimum lot risks when it is more than allowed.
7. **exposure** (story 7): the open risk per currency (a buy of XAUUSD is long XAU, short USD)
   before and after the trade, % of the balance.

Same request, same answer: no clock, no random source, no file but the frozen config."""

from __future__ import annotations

import math
import tomllib
from functools import cache
from typing import Any

from app.check.models import (
    VERDICT_RANK,
    Check,
    OpenPosition,
    TradeCheckRequest,
    TradeCheckResponse,
    Verdict,
)
from app.config import CONFIG_DIR, instruments
from app.live.evaluate import volatility_from_bars
from app.scoring.lots import ContractSpec, direct_rate, lots_for_risk


class UnknownInstrument(ValueError):
    """An instrument ai-service has no specs for (answered with 422)."""

    def __init__(self, field: str, symbol: str):
        super().__init__(f"unknown instrument {symbol!r}")
        self.field = field


@cache
def settings() -> dict[str, Any]:
    with open(CONFIG_DIR / "checks.toml", "rb") as f:
        return tomllib.load(f)


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), digits)


def currencies(symbol: str) -> tuple[str, str]:
    """(base, quote): XAUUSD -> (XAU, USD), USDJPY -> (USD, JPY)."""
    return symbol[:3], instruments()[symbol].quote_currency


# --- story 1: cost -------------------------------------------------------------------------


def cost_parts(req: TradeCheckRequest) -> dict[str, Any]:
    """The cost per unit (price units, round trip) and where each part came from."""
    inst = instruments()[req.instrument]
    spread, spread_ts = req.spread, None
    if spread is None and req.bars.get("15m"):
        last = req.bars["15m"][-1]
        spread, spread_ts = last.spread, last.ts
    commission = req.commission_per_unit
    source = "request"
    if commission is None:
        commission, source = inst.commission, "config"
    return {
        "spread": spread,
        "spread_bar_ts": spread_ts.isoformat().replace("+00:00", "Z") if spread_ts else None,
        "commission": commission,
        "commission_source": source if commission is not None else None,
        "sl_slippage": inst.sl_slippage or 0.0,
    }


def cost_check(req: TradeCheckRequest, parts: dict[str, Any]) -> Check:
    if parts["spread"] is None:
        return Check(id="cost", verdict=Verdict.unavailable, reason="no_spread",
                     notes=["send spread, or 15m bars whose last bar has one"])  # fmt: skip
    notes = []
    commission = parts["commission"]
    if commission is None:
        commission = 0.0
        notes.append(f"no commission is known for {req.instrument}: counted as 0")
    cost = parts["spread"] + commission + parts["sl_slippage"]
    risk = abs(req.entry - req.sl)
    cost_r = cost / risk
    c = settings()["cost"]
    if cost_r < c["support_below_r"]:
        verdict, reason = Verdict.support, "cost_small"
    elif cost_r <= c["against_above_r"]:
        verdict, reason = Verdict.caution, "cost_notable"
    else:
        verdict, reason = Verdict.against, "cost_large"
    numbers = {k: parts[k] for k in ("spread", "spread_bar_ts", "commission_source")}
    numbers |= {
        "commission": _r(commission, 6),
        "sl_slippage": _r(parts["sl_slippage"], 6),
        "cost": _r(cost, 6),
        "risk_distance": _r(risk, 6),
        "cost_r": _r(cost_r),
    }
    return Check(id="cost", verdict=verdict, reason=reason, numbers=numbers, notes=notes)


# --- story 2: range --------------------------------------------------------------------------


def range_check(req: TradeCheckRequest) -> Check:
    if req.instrument != "XAUUSD":
        return Check(id="range", verdict=Verdict.unavailable, reason="not_supported")
    vo = volatility_from_bars(req.instrument, req.bars, req.calendar, req.as_of)
    if vo.status != "ok":
        return Check(id="range", verdict=Verdict.unavailable, reason=vo.status)
    q = vo.range_usd
    numbers: dict[str, Any] = {
        "model": vo.model,
        "day": vo.day,
        "level": vo.level,
        "range_usd_p20": q.p20,
        "range_usd_p50": q.p50,
        "range_usd_p80": q.p80,
        "sl_distance": _r(abs(req.entry - req.sl), 6),
        "news_today": [n.title for n in vo.news],
    }
    if req.tp is None:
        return Check(id="range", verdict=Verdict.unavailable, reason="no_tp", numbers=numbers,
                     notes=["no target: only the day's range is given"])  # fmt: skip
    dist = abs(req.tp - req.entry)
    numbers["tp_distance"] = _r(dist, 6)
    numbers["tp_over_p50"] = _r(dist / q.p50)
    limit = getattr(q, settings()["range"]["caution_above"])
    notes = ["the range is the whole day's high to low (02:00-16:45 New York), not the move "
             "left from now, and says nothing about direction"]  # fmt: skip
    if dist > limit:
        return Check(id="range", verdict=Verdict.caution, reason="tp_beyond_p80",
                     numbers=numbers, notes=notes)  # fmt: skip
    return Check(id="range", verdict=Verdict.support, reason="tp_within_range",
                 numbers=numbers, notes=notes)  # fmt: skip


# --- story 6: size ---------------------------------------------------------------------------


def size_check(req: TradeCheckRequest, cost: float | None) -> tuple[Check, float | None]:
    """The check and the lots (None when not feasible)."""
    spec, account = req.instrument_spec, req.account
    base, quote = currencies(req.instrument)
    quote = spec.quote_currency or quote
    rate = direct_rate(base, quote, account.currency, req.entry)
    allowed = account.balance * req.risk.risk_per_trade_pct / 100
    sized = lots_for_risk(
        allowed, req.entry, req.sl,
        ContractSpec(spec.contract_size, spec.lot_step, quote, spec.min_lot, spec.max_lot),
        account.currency, rate, cost,
    )  # fmt: skip
    numbers: dict[str, Any] = {
        "risk_allowed": _r(allowed, 2),
        "risk_per_lot": _r(sized.risk_per_lot, 2),
        "cost_in_risk": cost is not None,
    }
    if sized.risk_per_lot is None:
        return Check(id="size", verdict=Verdict.unavailable, reason="no_rate",
                     numbers=numbers, notes=list(sized.warnings)), None  # fmt: skip
    if sized.feasible:
        risk = sized.lots * sized.risk_per_lot
        numbers |= {"lots": sized.lots, "risk": _r(risk, 2),
                    "risk_pct": _r(100 * risk / account.balance, 3)}  # fmt: skip
        return Check(id="size", verdict=Verdict.support, reason="size_ok", numbers=numbers,
                     notes=list(sized.warnings)), sized.lots  # fmt: skip
    min_risk = spec.min_lot * sized.risk_per_lot
    numbers |= {
        "lots": 0.0,
        "min_lot": spec.min_lot,
        "min_lot_risk": _r(min_risk, 2),
        "min_lot_risk_pct": _r(100 * min_risk / account.balance, 3),
        "balance_for_min_lot": _r(100 * min_risk / req.risk.risk_per_trade_pct, 2),
    }
    return Check(id="size", verdict=Verdict.against, reason="below_min_lot", numbers=numbers,
                 notes=["the user chooses: skip the trade, or take the minimum lot at "
                        f"{numbers['min_lot_risk_pct']}% risk"]), None  # fmt: skip


# --- story 7: exposure -----------------------------------------------------------------------


def position_risk(p: OpenPosition, account_ccy: str) -> tuple[dict[str, float], str | None]:
    """Signed risk per currency in the account currency (+ long, - short), or a note."""
    if p.instrument not in instruments():
        raise UnknownInstrument("open_positions", p.instrument)
    inst = instruments()[p.instrument]
    base, quote = currencies(p.instrument)
    rate = direct_rate(base, quote, account_ccy, p.entry)
    if rate is None:
        return {}, f"{p.instrument}: no rate from {quote} to {account_ccy}, left out"
    risk = abs(p.entry - p.sl) * p.lots * inst.contract_size * rate
    sign = 1.0 if p.direction == "buy" else -1.0
    return {base: sign * risk, quote: -sign * risk}, None


def exposure(positions: list[OpenPosition], account_ccy: str) -> tuple[dict[str, float], list]:
    out: dict[str, float] = {}
    notes = []
    for p in positions:
        legs, note = position_risk(p, account_ccy)
        if note:
            notes.append(note)
        for ccy, v in legs.items():
            out[ccy] = out.get(ccy, 0.0) + v
    return out, notes


def same_side(positions: list[OpenPosition], new: OpenPosition, account_ccy: str) -> int:
    """Open positions on the same side of at least one of the new trade's currencies (a long
    XAUUSD and a short EURUSD are both short USD)."""
    legs, _ = position_risk(new, account_ccy)
    n = 0
    for p in positions:
        other, _ = position_risk(p, account_ccy)
        if any(c in other and other[c] * v > 0 for c, v in legs.items()):
            n += 1
    return n


def exposure_check(req: TradeCheckRequest, lots: float | None) -> Check:
    if lots is None:
        return Check(id="exposure", verdict=Verdict.unavailable, reason="no_size")
    balance = req.account.balance
    limit = req.max_currency_risk_pct or settings()["exposure"]["max_currency_risk_pct"]
    new = OpenPosition(instrument=req.instrument, direction=req.direction, entry=req.entry,
                       sl=req.sl, lots=lots)  # fmt: skip
    before, notes = exposure(req.open_positions, req.account.currency)
    after, _ = exposure([*req.open_positions, new], req.account.currency)
    pct = {ccy: _r(100 * v / balance, 3) for ccy, v in sorted(after.items())}
    numbers: dict[str, Any] = {
        "limit_pct": limit,
        "before_pct": {ccy: _r(100 * v / balance, 3) for ccy, v in sorted(before.items())},
        "after_pct": pct,
        "same_side_open": same_side(req.open_positions, new, req.account.currency),
    }
    over = [c for c in currencies(req.instrument) if abs(pct.get(c) or 0) > limit]
    if over:
        numbers["over_limit"] = over
        return Check(id="exposure", verdict=Verdict.caution, reason="currency_over_limit",
                     numbers=numbers, notes=notes)  # fmt: skip
    return Check(id="exposure", verdict=Verdict.support, reason="exposure_ok", numbers=numbers,
                 notes=notes)  # fmt: skip


# --- the answer ------------------------------------------------------------------------------


def overall(checks: list[Check]) -> Verdict:
    ran = [c.verdict for c in checks if c.verdict != Verdict.unavailable]
    if not ran:
        return Verdict.unavailable
    return max(ran, key=VERDICT_RANK.__getitem__)


def check_trade(req: TradeCheckRequest) -> TradeCheckResponse:
    if req.instrument not in instruments():
        raise UnknownInstrument("instrument", req.instrument)
    parts = cost_parts(req)
    cost = cost_check(req, parts)
    cost_unit = cost.numbers.get("cost") if cost.verdict != Verdict.unavailable else None
    size, lots = size_check(req, cost_unit)
    checks = [cost, range_check(req), size, exposure_check(req, lots)]
    return TradeCheckResponse(verdict=overall(checks), checks=checks,
                              versions={"checks": settings()["version"]})  # fmt: skip
