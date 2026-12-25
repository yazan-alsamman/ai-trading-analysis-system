"""Fixed synthetic histories and the parts of the weak-point output that step E5d must leave
unchanged (segment and detector weak points, the funnel, the Layer A list, the what-if list and
the contributions without their E5d delta), plus the Layer A total and Layer B p_good.

The reference file e5d_reference.json was written from commit 9457ca7 (step E5c) by
``python -m tests.trader.e5d_reference`` before any E5d rule existed. Synthetic only."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from app.trader import weak_points as W
from app.trader.engine import evaluate
from app.trader.engine.config import default_engine_config
from app.trader.engine.history import CashFlow, History, Trade
from app.trader.engine.score import rule_score
from app.trader.final_score import default_layer_b, feature_values

PATH = Path(__file__).with_name("e5d_reference.json")
MONDAY = datetime(2026, 3, 2)
CFG = default_engine_config()
STATUSES = {d: ("unvalidated", None) for d in W.DETECTORS}


def _tr(i, open_, hold=10.0, pnl=1.0, side="buy", vol=0.01, stop=True):
    close = open_ + timedelta(minutes=hold)
    sl = (3690.0 if side == "buy" else 3710.0) if stop else None
    return Trade(trade_id=str(i), side=side, volume=vol, open_time=open_, close_time=close,
                 entry_price=3700.0, exit_price=3700.0, initial_known=True, sl_initial=sl,
                 tp_initial=None, sl_final=sl, tp_final=None, commission=-0.1, swap=0.0,
                 net_pnl=pnl, open_utc=open_, close_utc=close)  # fmt: skip


def _hist(trades, balance=10_000.0, flows=()):
    trades = tuple(sorted(trades, key=lambda t: (t.open_time, t.trade_id)))
    return History(trades=trades, currency="USD", contract_size=100.0, starting_balance=balance,
                   cash_flows=tuple(flows))  # fmt: skip


def histories() -> dict[str, History]:
    out = {}
    # shorts lose, longs win (a planted direction segment)
    out["planted"] = _hist(
        [
            _tr(
                i,
                MONDAY + timedelta(hours=3 * i),
                side="sell" if i % 2 == 0 else "buy",
                pnl=-6.0 if i % 2 == 0 else 4.0,
            )
            for i in range(40)
        ]
    )
    out["planted_large_balance"] = replace(out["planted"], starting_balance=100_000.0)
    # bursts after losses, bigger size, some trades without a stop, a deposit in the middle
    trades, t, k = [], MONDAY.replace(hour=8), 0
    for day in range(30):
        start = MONDAY.replace(hour=8) + timedelta(days=day)
        t = start
        for j in range(4):
            loss = (day + j) % 3 == 0
            vol = 0.03 if j > 0 and (day + j - 1) % 3 == 0 else 0.01
            trades.append(_tr(k, t, hold=12, pnl=(-9.0 if loss else 5.0) * vol / 0.01,
                              vol=vol, stop=(k % 7 != 0)))  # fmt: skip
            t += timedelta(minutes=20 if loss else 95)
            k += 1
    flows = [CashFlow(MONDAY + timedelta(days=15), 2_000.0, "deposit")]
    out["bursts"] = _hist(trades, 5_000.0, flows)
    out["short"] = _hist([_tr(i, MONDAY + timedelta(hours=5 * i), pnl=(-3.0 if i % 3 else 2.0))
                          for i in range(12)])  # fmt: skip
    out["no_balance"] = replace(out["bursts"], starting_balance=None)
    return out


def snapshot(history: History) -> dict:
    ev = evaluate(history, None, None, CFG)
    n = len(history.trades)
    score = rule_score(ev.features, ev.detectors, n, CFG.score, CFG.minimum)
    layer_b = default_layer_b()
    found = W.weak_points(ev, score if score.total is not None else None, CFG, STATUSES, layer_b)
    wp = dict(found["weak_points"])
    wp["items"] = [w for w in wp["items"] if w["kind"] != "model"]
    wp.pop("not_shown")  # counts model candidates too
    contrib = found["contributions"]
    if contrib is not None:
        contrib = {**contrib, "groups": [{k: v for k, v in g.items() if k != "delta"}
                                         for g in contrib["groups"]]}  # fmt: skip
    p_good = layer_b.p_good(feature_values(ev.features)) if n >= 10 else None
    return {"rule_score_total": score.total, "p_good": p_good, "weak_points": wp,
            "contributions": contrib, "what_if": found["what_if"]}  # fmt: skip


def snapshots() -> dict:
    return json.loads(json.dumps({k: snapshot(h) for k, h in histories().items()}))


if __name__ == "__main__":
    PATH.write_text(json.dumps(snapshots(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("written", PATH.name)
