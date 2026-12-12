"""The rule score of a finished coach session, out of 100 (docs/coach-simulator.md). Pure.

The score judges the process (risk, execution, discipline) far more than the result: outcome
is 10 points of 100. Every rule has fixed, documented thresholds; every point lost names the
trade and the moment that cost it, so the AI report can only explain, never invent.

| axis       | max | rules                                                                  |
|------------|-----|------------------------------------------------------------------------|
| risk       | 40  | stop on every trade 15, risk per trade 10, drawdown 10, planned R:R 5  |
| execution  | 25  | exit efficiency 10, win/loss size 10, entry timing 5                   |
| discipline | 25  | no widened stops 8, no revenge trades 7, no overtrading 5, news 5      |
| outcome    | 10  | the result in R (net P/L over the risk taken), not in dollars          |

Rules from Fadi's review (2026-12-12):
- every fault is counted once: a trade without a stop loses the stop points only; the risk,
  R:R and news rules judge the trades that had one;
- a hard cap: one trade without a stop or risking more than 2% caps the total at RISK_CAP;
- not trading is a valid decision: a session without trades is not scored (and not punished),
  and staying out around a release keeps the news points;
- the outcome is in R, so scenarios with very different ranges (2020, SVB) compare.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.sim.engine import SimState, Trade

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


def _widened(e) -> bool:
    old = e.data.get("old", {}).get("stop_loss")
    new = e.data.get("new", {}).get("stop_loss")
    if old is None:
        return False
    if new is None:
        return True
    return new < old if e.data.get("side") == "buy" else new > old


def score(state: SimState, ctx: Context) -> dict[str, Any]:
    trades = sorted(state.trades, key=lambda t: t.entry_time)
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
                "exit_efficiency", "execution", 10 * eff, 10, "كفاءة الخروج",
                f"بالصفقات الرابحة أخذت {eff * 100:.0f}% من أفضل حركة كانت متاحة.",
                eff * 100,
            )
        )  # fmt: skip
    else:
        findings.append(
            Finding("exit_efficiency", "execution", 0, 10, "كفاءة الخروج", "ما في صفقة رابحة.")
        )

    avg_win = sum(t.pnl for t in winners) / len(winners) if winners else 0.0
    avg_loss = -sum(t.pnl for t in losers) / len(losers) if losers else 0.0
    if not losers:
        payoff_points, payoff, payoff_text = 10.0, None, "ما في صفقة خاسرة."
    elif not winners:
        payoff_points, payoff, payoff_text = 0.0, 0.0, "كل الصفقات خسرت."
    else:
        payoff = avg_win / max(avg_loss, 1e-9)
        payoff_points = _band(-payoff, [(-1.5, 10), (-1.0, 7), (-0.7, 4)], 1)
        payoff_text = (
            f"متوسط الربح {avg_win:.0f}$ مقابل متوسط الخسارة {avg_loss:.0f}$ (النسبة {payoff:.2f})."
        )
    findings.append(
        Finding(
            "payoff", "execution", payoff_points, 10, "حجم الربح مقابل الخسارة", payoff_text,
            payoff,
        )
    )  # fmt: skip

    timed = [t for t in trades if ctx.atr_at_entry.get(t.id)]
    if timed:
        good = sum(1 for t in timed if t.mae <= ctx.atr_at_entry[t.id])
        findings.append(
            Finding(
                "entry_timing", "execution", 5 * good / len(timed), 5, "توقيت الدخول",
                f"{good} من {len(timed)} صفقات ما رجعت ضدك أكتر من ATR واحد (15 دقيقة).",
                good / len(timed) * 100,
            )
        )  # fmt: skip
    else:
        findings.append(
            Finding("entry_timing", "execution", 2.5, 5, "توقيت الدخول", "ما في بيانات ATR.")
        )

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
