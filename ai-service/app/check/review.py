"""``POST /v1/strategy/review`` (story 11): is a strategy's record an edge or luck?

The mean net R a trade with a weekly block bootstrap (``app.research.decide.bootstrap``: the
trades of one week move together), its 95% interval, the win rate against the break-even win
rate, and the trades still needed for t >= 2 at the same mean and spread. "Shown" only when the
interval's lower end is above 0. Fixed seed: the same trades give the same answer."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from app.check.models import StrategyReviewRequest, StrategyReviewResponse, TradeRecord, Verdict
from app.check.trade import _r, settings
from app.research.decide import block_ids, bootstrap


def net_r(t: TradeRecord) -> float:
    """The record's net R: as sent, or (exit - entry) / |entry - sl| minus the cost in R."""
    if t.net_r is not None:
        return float(t.net_r)
    risk = abs(t.entry - t.sl)
    sign = 1.0 if t.direction == "buy" else -1.0
    return sign * (t.exit - t.entry) / risk - (t.cost_per_unit or 0.0) / risk


def review(req: StrategyReviewRequest) -> StrategyReviewResponse:
    cfg = settings()["review"]
    versions = {"checks": settings()["version"]}
    r = np.array([net_r(t) for t in req.trades])
    n = len(r)
    notes = []
    if any(t.net_r is None and t.cost_per_unit is None for t in req.trades):
        notes.append("some trades came without a cost: their net R is before costs")
    wins, losses = r[r > 0], r[r <= 0]
    numbers: dict = {
        "trades": n,
        "mean_r": _r(r.mean()),
        "total_r": _r(r.sum(), 3),
        "win_rate": _r(len(wins) / n),
    }
    if len(wins) and len(losses) and losses.mean() < 0:
        numbers["breakeven_win_rate"] = _r(-losses.mean() / (wins.mean() - losses.mean()))
    if n < cfg["min_trades"]:
        numbers["min_trades"] = cfg["min_trades"]
        return StrategyReviewResponse(strategy=req.strategy, verdict=Verdict.unavailable,
                                      reason="too_few_trades", numbers=numbers, notes=notes,
                                      versions=versions)  # fmt: skip
    sd = float(r.std(ddof=1))
    se = sd / math.sqrt(n)
    entry = pd.DatetimeIndex([t.entry_ts for t in req.trades])
    (star,), k = bootstrap([r], block_ids(entry, cfg["block_weeks"]), cfg["boot"],
                           np.random.default_rng(cfg["seed"]))  # fmt: skip
    lo, hi = np.percentile(star, [2.5, 97.5])
    numbers |= {"sd_r": _r(sd), "se_r": _r(se), "t": _r(r.mean() / se if se > 0 else None, 3),
                "ci95_low": _r(lo), "ci95_high": _r(hi), "weeks": k}  # fmt: skip
    mean = float(r.mean())
    if lo > 0:
        verdict, reason = Verdict.support, "edge_shown"
    elif mean <= 0:
        verdict, reason = Verdict.against, "no_edge"
    else:
        verdict, reason = Verdict.caution, "not_shown_yet"
        need = math.ceil((cfg["t_target"] * sd / mean) ** 2)
        numbers["trades_needed"] = need
        numbers["trades_to_go"] = max(need - n, 0)
    notes.append("past trades do not promise future ones")
    return StrategyReviewResponse(strategy=req.strategy, verdict=verdict, reason=reason,
                                  numbers=numbers, notes=notes, versions=versions)  # fmt: skip
