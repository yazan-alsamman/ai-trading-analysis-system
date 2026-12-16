"""The rule score of a finished coach session, out of 100 (docs/coach-simulator.md). Pure.

The score judges the process (risk, execution, discipline) far more than the result: outcome
is 10 points of 100. Every rule has fixed, documented thresholds; every point lost names the
trade and the moment that cost it, so the AI report can only explain, never invent.

| axis       | max | rules                                                                  |
|------------|-----|------------------------------------------------------------------------|
| risk       | 40  | stop on every trade 15, risk per trade 10, drawdown 10, planned R:R 5  |
| execution  | 25  | exit efficiency 8, win/loss size 8, entry timing 4, management 5       |
| discipline | 25  | no widened stops 8, no revenge trades 7, no overtrading 5, news 5      |
| outcome    | 10  | the result in R (net P/L over the risk taken), not in dollars          |

Rules from Fadi's review (2026-12-12):
- every fault is counted once: a trade without a stop loses the stop points only; the risk,
  R:R and news rules judge the trades that had one;
- a hard cap: one trade without a stop or risking more than 2% caps the total at RISK_CAP;
- not trading is a valid decision: a session without trades is not scored (and not punished),
  and staying out around a release keeps the news points;
- the outcome is in R, so scenarios with very different ranges (2020, SVB) compare.

Management (Elias's review, 2026-12-13): a position that went 1R in your favour should be
managed, by moving the stop to the entry or beyond, or by closing part of it at 1R or more
("التأمين"). A partial close is merged back into its position for every other rule, so it
never counts as an extra trade.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.sim.engine import Event, SimState, Trade

STOP_GRACE = timedelta(minutes=5)  # a stop set this soon after the entry still counts
REVENGE_WINDOW = timedelta(minutes=15)
NEWS_WINDOW = timedelta(minutes=15)
RISK_OK_PCT = 1.0
RISK_MAX_PCT = 2.0
RISK_CAP = 55.0  # the most a session with a stopless or oversized trade can score
NOMINAL_R_PCT = 1.0  # the R of a trade without a stop: 1% of the equity at the entry


@dataclass
class Finding:
    key: str
    axis: str
    points: float
    max: float
    title_ar: str
    detail_ar: str
    value: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "axis": self.axis,
            "points": round(self.points, 1),
            "max": self.max,
            "title_ar": self.title_ar,
            "detail_ar": self.detail_ar,
            "value": None if self.value is None else round(self.value, 2),
        }


@dataclass
class Mistake:
    kind: str
    at: datetime
    trade_id: int | None
    detail_ar: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "at": self.at.isoformat(),
            "trade_id": self.trade_id,
            "detail_ar": self.detail_ar,
        }


@dataclass
class Context:
    """What the service knows beyond the state: the ATR (15m) at each entry, the high-impact
    events inside the scenario, buy-and-hold over the scenario, the scenario's trading days."""

    atr_at_entry: dict[int, float] = field(default_factory=dict)
    events: list[tuple[datetime, str]] = field(default_factory=list)
    buy_hold_pct: float | None = None
    trading_days: float = 1.0


def _grade(total: float) -> str:
    for limit, grade in ((85, "A"), (70, "B"), (55, "C"), (40, "D")):
        if total >= limit:
            return grade
    return "F"


def _band(value: float, bands: list[tuple[float, float]], otherwise: float) -> float:
    """The points of the first band whose limit ``value`` does not exceed."""
    for limit, points in bands:
        if value <= limit:
            return points
    return otherwise


def first_stop(state: SimState, trade: Trade) -> float | None:
    """The initial stop, or one set within STOP_GRACE of the entry."""
    if trade.initial_stop_loss is not None:
        return trade.initial_stop_loss
    for e in state.events:
        if (
            e.kind == "levels_changed"
            and e.position_id == trade.id
            and e.data.get("new", {}).get("stop_loss") is not None
            and e.at - trade.entry_time <= STOP_GRACE
        ):
            return e.data["new"]["stop_loss"]
    return None


def risk_pct(state: SimState, trade: Trade) -> float | None:
    stop = first_stop(state, trade)
    if stop is None or trade.equity_at_open <= 0:
        return None
    risk = abs(trade.entry_price - stop) * trade.lots * state.contract_size
    risk += trade.cost if trade.cost is not None else trade.lots * state.cost_per_lot
    return risk / trade.equity_at_open * 100


def r_multiple(state: SimState, trade: Trade) -> float:
    """Net P/L over the risk at the first stop (or NOMINAL_R_PCT of the equity without one)."""
    pct = risk_pct(state, trade)
    if pct is None or pct <= 0:
        pct = NOMINAL_R_PCT
    return trade.pnl / (trade.equity_at_open * pct / 100)


def merge_parts(trades: list[Trade]) -> list[Trade]:
    """One trade per position: partial closes are folded into the position they came from
    (lots and money summed, the exit price weighted by lots, the last exit kept)."""
    groups: dict[int, list[Trade]] = {}
    for t in trades:
        groups.setdefault(t.position_id or t.id, []).append(t)
    merged = []
    for pid, parts in groups.items():
        if len(parts) == 1 and not parts[0].partial:
            merged.append(parts[0])
            continue
        parts.sort(key=lambda t: (t.exit_time, t.partial is False))
        last = parts[-1]
        lots = sum(t.lots for t in parts)
        risks = [t.risk_usd for t in parts if t.risk_usd is not None]
        merged.append(
            last.model_copy(
                update={
                    "id": pid, "lots": round(lots, 8),
                    "exit_price": sum(t.exit_price * t.lots for t in parts) / lots,
                    "risk_usd": round(sum(risks), 2) if risks else None,
                    "mae": max(t.mae for t in parts), "mfe": max(t.mfe for t in parts),
                    "gross": round(sum(t.gross for t in parts), 2),
                    "cost": round(sum(t.cost for t in parts), 2),
                    "pnl": round(sum(t.pnl for t in parts), 2),
                    "position_id": None, "partial": False,
                }
            )
        )  # fmt: skip
    return merged


def _protects(e: Event) -> bool:
    """A stop moved to the entry or beyond: the trade can no longer lose (cost aside)."""
    new = e.data.get("new", {}).get("stop_loss")
    entry = e.data.get("entry_price")
    if new is None or entry is None:
        return False
    return new >= entry if e.data.get("side") == "buy" else new <= entry


def _management(
    state: SimState, trades: list[Trade], stops: dict[int, float | None], ctx: Context
) -> tuple[Finding, list[Mistake], list[str]]:
    """Did the positions that went 1R in your favour get managed (stop to the entry, a part
    closed at 1R or more) or keep that 1R to the exit? Every move of a stop or target is
    listed in the detail."""
    eligible = 0
    credit = 0.0
    mistakes: list[Mistake] = []
    notes: list[str] = []
    for t in trades:
        unit = abs(t.entry_price - stops[t.id]) if stops[t.id] is not None else None
        unit = unit or ctx.atr_at_entry.get(t.id)
        moves = [e for e in state.events if e.kind == "levels_changed" and e.position_id == t.id]
        parts = [
            e for e in state.events
            if e.kind == "position_closed" and e.position_id == t.id and e.data.get("partial")
        ]  # fmt: skip
        for e in moves:
            old, new = e.data.get("old", {}), e.data.get("new", {})
            if old.get("take_profit") != new.get("take_profit"):
                notes.append(f"#{t.id}: الهدف {old.get('take_profit')} ← {new.get('take_profit')}")
            if old.get("stop_loss") != new.get("stop_loss"):
                notes.append(f"#{t.id}: الوقف {old.get('stop_loss')} ← {new.get('stop_loss')}")
        if not unit or t.mfe < unit:
            continue
        eligible += 1
        sign = 1 if t.side == "buy" else -1
        best = 0.0
        kept = (t.exit_price - t.entry_price) * sign
        if any(_protects(e) for e in moves) or kept >= unit:
            best = 1.0  # secured, or the 1R was kept to the exit (a target hit counts)
        for e in parts:
            gain = (e.price - t.entry_price) * sign if e.price is not None else 0.0
            if gain >= unit:
                best = 1.0
            elif gain > 0:
                best = max(best, 0.5)
        credit += best
        if best == 0.0 and t.pnl < 0:
            mistakes.append(
                Mistake(
                    "gave_back", t.exit_time, t.id,
                    f"الصفقة #{t.id} صارت رابحة 1R أو أكتر وما أمّنتها (ما نقلت الوقف للدخول "
                    "ولا سكّرت جزء)، ورجعت سكّرت خسارة.",
                )
            )  # fmt: skip
    if eligible:
        points = 5 * credit / eligible
        detail = (
            f"{eligible} صفقة وصلت ربح 1R أو أكتر، أمّنت منها ما يعادل {credit:g}: "
            "نقل الوقف للدخول، أو إغلاق جزء عند 1R أو أكتر، أو الخروج بربح 1R أو أكتر علامة "
            "كاملة، وإغلاق جزء بربح أقل نص علامة."
        )
    else:
        points = 5.0
        detail = "ما وصلت أي صفقة لربح 1R، فما في شي لازم ينأمّن."
    if notes:
        detail += " التحريكات: " + "، ".join(notes[:8]) + "."
    finding = Finding(
        "management", "execution", points, 5, "إدارة الصفقة والتأمين", detail,
        credit / eligible * 100 if eligible else None,
    )  # fmt: skip
    return finding, mistakes, notes


def _widened(e) -> bool:
    old = e.data.get("old", {}).get("stop_loss")
    new = e.data.get("new", {}).get("stop_loss")
    if old is None:
        return False
    if new is None:
        return True
    return new < old if e.data.get("side") == "buy" else new > old


def score(state: SimState, ctx: Context) -> dict[str, Any]:
    trades = sorted(merge_parts(state.trades), key=lambda t: t.entry_time)
    equity = state.equity()
    return_pct = (equity / state.initial_balance - 1) * 100
    base = {
        "trades": len(trades),
        "return_pct": round(return_pct, 2),
        "max_drawdown_pct": round(state.max_drawdown_pct, 2),
        "buy_hold_pct": None if ctx.buy_hold_pct is None else round(ctx.buy_hold_pct, 2),
        "stop_outs": state.stop_outs,
    }
    if not trades:
        return {
            **base,
            "status": "no_trades",
            "total": None,
            "grade": None,
            "axes": {},
            "findings": [],
            "mistakes": [],
        }

    findings: list[Finding] = []
    mistakes: list[Mistake] = []
    n = len(trades)

    # --- risk ----------------------------------------------------------------------------
    stops = {t.id: first_stop(state, t) for t in trades}
    with_stop = sum(1 for t in trades if stops[t.id] is not None)
    for t in trades:
        if stops[t.id] is None:
            mistakes.append(
                Mistake("no_stop", t.entry_time, t.id, f"الصفقة #{t.id} فُتحت بدون وقف خسارة.")
            )
    findings.append(
        Finding(
            "stop_coverage", "risk", 15 * with_stop / n, 15, "وقف الخسارة",
            f"{with_stop} من {n} صفقات كان لها وقف خسارة خلال 5 دقائق من الدخول.",
            with_stop / n * 100,
        )
    )  # fmt: skip

    stopped = [t for t in trades if stops[t.id] is not None]
    risk_points = []
    risks = []
    for t in stopped:
        pct = risk_pct(state, t)
        if pct is None:
            continue
        risks.append(pct)
        risk_points.append(_band(pct, [(1.0, 1.0), (2.0, 0.75), (3.0, 0.4), (5.0, 0.15)], 0.0))
        if pct > RISK_MAX_PCT:
            mistakes.append(
                Mistake(
                    "oversized", t.entry_time, t.id,
                    f"الصفقة #{t.id} خاطرت بـ {pct:.1f}% من الحساب (الحد المقبول 1-2%).",
                )
            )  # fmt: skip
    avg_risk = sum(risks) / len(risks) if risks else None
    risk_score = 10 * sum(risk_points) / len(risk_points) if risk_points else 0.0
    findings.append(
        Finding(
            "risk_per_trade", "risk", risk_score, 10, "المخاطرة بالصفقة",
            (
                f"متوسط المخاطرة {avg_risk:.1f}% من الحساب بالصفقات اللي إلها وقف."
                if avg_risk is not None
                else "ولا صفقة كان إلها وقف، فالمخاطرة ما بتنقاس."
            ),
            avg_risk,
        )
    )  # fmt: skip

    dd = state.max_drawdown_pct
    dd_points = 0.0 if state.stop_outs else _band(dd, [(3, 10), (6, 7), (10, 4), (20, 1)], 0)
    findings.append(
        Finding(
            "drawdown", "risk", dd_points, 10, "أقصى تراجع",
            f"أقصى تراجع بالحساب {dd:.1f}%."
            + (" الحساب وصل لإغلاق قسري (stop out)." if state.stop_outs else ""),
            dd,
        )
    )  # fmt: skip

    rr_points = []
    for t in stopped:
        sl, tp = stops[t.id], t.initial_take_profit
        if tp is None:
            rr_points.append(0.2)
        else:
            rr = abs(tp - t.entry_price) / max(abs(t.entry_price - sl), 1e-9)
            rr_points.append(_band(-rr, [(-2.0, 1.0), (-1.5, 0.8), (-1.0, 0.4)], 0.0))
    rr_score = 5 * sum(rr_points) / len(rr_points) if rr_points else 0.0
    findings.append(
        Finding(
            "planned_rr", "risk", rr_score, 5, "نسبة العائد للمخاطرة المخططة",
            "يُحسب من الهدف والوقف عند الدخول: 2 أو أكثر علامة كاملة.",
        )
    )  # fmt: skip

    # --- execution -----------------------------------------------------------------------
    winners = [t for t in trades if t.pnl > 0]
    losers = [t for t in trades if t.pnl <= 0]
    if winners:
        effs = []
        for t in winners:
            move = (t.exit_price - t.entry_price) * (1 if t.side == "buy" else -1)
            effs.append(max(0.0, min(1.0, move / t.mfe)) if t.mfe > 1e-9 else 1.0)
        eff = sum(effs) / len(effs)
        findings.append(
            Finding(
                "exit_efficiency", "execution", 8 * eff, 8, "كفاءة الخروج",
                f"بالصفقات الرابحة أخذت {eff * 100:.0f}% من أفضل حركة كانت متاحة.",
                eff * 100,
            )
        )  # fmt: skip
    else:
        findings.append(
            Finding("exit_efficiency", "execution", 0, 8, "كفاءة الخروج", "ما في صفقة رابحة.")
        )

    avg_win = sum(t.pnl for t in winners) / len(winners) if winners else 0.0
    avg_loss = -sum(t.pnl for t in losers) / len(losers) if losers else 0.0
    if not losers:
        payoff_points, payoff, payoff_text = 8.0, None, "ما في صفقة خاسرة."
    elif not winners:
        payoff_points, payoff, payoff_text = 0.0, 0.0, "كل الصفقات خسرت."
    else:
        payoff = avg_win / max(avg_loss, 1e-9)
        payoff_points = _band(-payoff, [(-1.5, 8), (-1.0, 5.5), (-0.7, 3)], 1)
        payoff_text = (
            f"متوسط الربح {avg_win:.0f}$ مقابل متوسط الخسارة {avg_loss:.0f}$ (النسبة {payoff:.2f})."
        )
    findings.append(
        Finding(
            "payoff", "execution", payoff_points, 8, "حجم الربح مقابل الخسارة", payoff_text,
            payoff,
        )
    )  # fmt: skip

    timed = [t for t in trades if ctx.atr_at_entry.get(t.id)]
    if timed:
        good = sum(1 for t in timed if t.mae <= ctx.atr_at_entry[t.id])
        findings.append(
            Finding(
                "entry_timing", "execution", 4 * good / len(timed), 4, "توقيت الدخول",
                f"{good} من {len(timed)} صفقات ما رجعت ضدك أكتر من ATR واحد (15 دقيقة).",
                good / len(timed) * 100,
            )
        )  # fmt: skip
    else:
        findings.append(
            Finding("entry_timing", "execution", 2, 4, "توقيت الدخول", "ما في بيانات ATR.")
        )

    managed, managed_mistakes, _ = _management(state, trades, stops, ctx)
    findings.append(managed)
    mistakes.extend(managed_mistakes)

    # --- discipline ----------------------------------------------------------------------
    widened = [e for e in state.events if e.kind == "levels_changed" and _widened(e)]
    for e in widened:
        mistakes.append(
            Mistake(
                "stop_widened", e.at, e.position_id,
                f"بالصفقة #{e.position_id} بعّدت وقف الخسارة أو شلته بدل ما تقبل الخسارة.",
            )
        )  # fmt: skip
    findings.append(
        Finding(
            "stop_widened", "discipline", max(0.0, 8 - 4 * len(widened)), 8, "عدم تبعيد الوقف",
            (
                f"بعّدت أو شلت الوقف {len(widened)} مرة."
                if widened
                else "ما بعّدت الوقف ولا مرة."
            ),
            len(widened),
        )
    )  # fmt: skip

    revenge = 0
    for loss in [t for t in trades if t.pnl < 0]:
        for t in trades:
            if (
                t.id != loss.id
                and loss.exit_time <= t.entry_time <= loss.exit_time + REVENGE_WINDOW
                and t.lots >= loss.lots
            ):
                revenge += 1
                mistakes.append(
                    Mistake(
                        "revenge", t.entry_time, t.id,
                        f"الصفقة #{t.id} فُتحت بعد خسارة الصفقة #{loss.id} بأقل من 15 دقيقة "
                        "وبنفس الحجم أو أكبر.",
                    )
                )  # fmt: skip
                break
    findings.append(
        Finding(
            "revenge", "discipline", max(0.0, 7 - 3.5 * revenge), 7, "التداول الانتقامي",
            (
                f"{revenge} صفقة انفتحت مباشرة بعد خسارة بنفس الحجم أو أكبر."
                if revenge
                else "ما فتحت صفقة انتقامية بعد أي خسارة."
            ),
            revenge,
        )
    )  # fmt: skip

    per_day = n / max(ctx.trading_days, 1.0)
    findings.append(
        Finding(
            "overtrading", "discipline", _band(per_day, [(6, 5), (10, 3), (15, 1)], 0), 5,
            "الإفراط بالتداول", f"{per_day:.1f} صفقة باليوم.", per_day,
        )
    )  # fmt: skip

    news_hits = 0
    for t in trades:
        pct = risk_pct(state, t)
        for at, title in ctx.events:
            exposed = at - NEWS_WINDOW <= t.entry_time <= at
            if exposed and pct is not None and pct > RISK_OK_PCT:
                news_hits += 1
                mistakes.append(
                    Mistake(
                        "news_risk", t.entry_time, t.id,
                        f"الصفقة #{t.id} فُتحت قبل خبر {title} بأقل من 15 دقيقة "
                        f"بمخاطرة {pct:.1f}%.",
                    )
                )  # fmt: skip
                break
    findings.append(
        Finding(
            "news", "discipline", max(0.0, 5 - 2.5 * news_hits), 5, "المخاطرة قبل الأخبار",
            (
                f"{news_hits} صفقة فُتحت قبل خبر قوي بمخاطرة فوق 1%."
                if news_hits
                else "ما دخلت قبل الأخبار القوية بمخاطرة كبيرة (الانتظار قرار صح)."
            ),
            news_hits,
        )
    )  # fmt: skip

    # --- outcome -------------------------------------------------------------------------
    total_r = sum(r_multiple(state, t) for t in trades)
    findings.append(
        Finding(
            "return", "outcome", _band(-total_r, [(-3, 10), (-1e-9, 7), (2, 4), (5, 2)], 0),
            10, "النتيجة", f"المجموع {total_r:+.1f}R (العائد {return_pct:+.2f}%).", total_r,
        )
    )  # fmt: skip

    axes: dict[str, dict[str, float]] = {}
    for f in findings:
        a = axes.setdefault(f.axis, {"points": 0.0, "max": 0.0})
        a["points"] += f.points
        a["max"] += f.max
    for a in axes.values():
        a["points"] = round(a["points"], 1)
    total = round(sum(f.points for f in findings), 1)
    reckless = [
        t for t in trades
        if stops[t.id] is None or (risk_pct(state, t) or 0.0) > RISK_MAX_PCT
    ]  # fmt: skip
    capped = bool(reckless) and total > RISK_CAP
    if capped:
        total = RISK_CAP
    mistakes.sort(key=lambda m: m.at)
    return {
        **base,
        "status": "scored",
        "total": total,
        "grade": _grade(total),
        "axes": axes,
        "win_rate_pct": round(len(winners) / n * 100, 1),
        "net_pnl": round(sum(t.pnl for t in trades), 2),
        "total_r": round(total_r, 2),
        "capped": capped,
        "cap": RISK_CAP if reckless else None,
        "findings": [f.as_dict() for f in findings],
        "mistakes": [m.as_dict() for m in mistakes],
    }
