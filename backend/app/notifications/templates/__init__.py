"""Rendering of notifications per channel and language (the texts are in ``messages.py``).

- Inbox / plain text: ``inbox(type, data, lang) -> (title, body)``.
- Telegram: HTML parse mode, every dynamic value escaped.
- Email: subject, plain-text part and HTML part (``dir="rtl"`` for Arabic).
- Push: a short title/body and a ``data`` map of strings for deep links.
"""

from __future__ import annotations

import html
from typing import Any

from app.ai.contract import round_levels
from app.notifications.templates.messages import CHANNEL_NAMES, TEXTS

LANGUAGES = ("ar", "en")
PUSH_BODY_MAX = 240


def t(lang: str, key: str, **kw: Any) -> str:
    texts = TEXTS.get(lang) or TEXTS["en"]
    template = texts.get(key) or TEXTS["en"][key]
    return template.format(**kw)


def num(value: Any, digits: int = 2) -> str:
    """``12345.678`` -> ``12,345.68``; None -> ``-``."""
    if value is None:
        return "-"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _signed(value: Any, digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{float(value):+,.{digits}f}"


# --- content ---------------------------------------------------------------------------------


def _plan_lines(plan: dict[str, Any] | None, lang: str, price_digits: int, qty_digits: int):
    if not plan:
        return [t(lang, "plan.none")]
    if plan.get("invalid_reason"):
        key = f"reason.{plan['invalid_reason']}"
        reason = t(lang, key) if key in TEXTS["en"] else plan["invalid_reason"]
        return [t(lang, "plan.invalid", reason=reason)]
    currency = plan.get("quote_currency") or "USDT"
    lines = [
        t(lang, "plan.header", account=num(plan.get("account_size"), 0), currency=currency),
        t(lang, "plan.entry", entry=num(plan.get("entry_ref"), price_digits)),
    ]
    if plan.get("stop") is not None:
        lines.append(t(lang, "plan.stop", stop=num(plan["stop"], price_digits)))
    for n, target in enumerate(plan.get("targets") or [], start=1):
        lines.append(
            t(
                lang,
                "plan.target",
                n=n,
                price=num(target.get("price"), price_digits),
                r=num(target.get("r"), 1),
                pct=num(target.get("close_pct"), 0),
            )
        )
    lines.append(
        t(
            lang,
            "plan.size",
            qty=num(plan.get("quantity"), qty_digits),
            notional=num(plan.get("notional"), 2),
            currency=currency,
        )
    )
    if plan.get("risk_amount") is not None:
        lines.append(
            t(
                lang,
                "plan.risk",
                risk=num(plan["risk_amount"], 2),
                currency=currency,
                risk_pct=num(plan.get("risk_pct"), 2),
                rr=num(plan.get("rr"), 2),
            )
        )
    return lines


def _track_record_line(record: dict[str, Any] | None, lang: str) -> list[str]:
    """Y17 (RECOMMENDATIONS_NOTIFY): the strategy's hit rate on this market, when it has one."""
    if not record or record.get("hit_rate") is None:
        return []
    return [
        t(
            lang,
            "signal.track_record",
            rate=num(record["hit_rate"] * 100, 0),
            n=record.get("decided", "?"),
            symbol=record.get("symbol", "?"),
            timeframe=record.get("timeframe", ""),
        )
    ]


def _signal(data: dict[str, Any], lang: str) -> tuple[str, str]:
    signal = data.get("signal") or {}
    instrument = data.get("instrument") or {}
    price_digits = instrument.get("price_precision")
    price_digits = 2 if price_digits is None else int(price_digits)
    qty_digits = instrument.get("quantity_precision")
    qty_digits = 4 if qty_digits is None else int(qty_digits)
    side = t(lang, f"side.{signal.get('side', 'buy')}")
    title = t(
        lang,
        "signal.title",
        side=side,
        symbol=instrument.get("symbol", "?"),
        timeframe=signal.get("timeframe", ""),
    )
    lines = [
        t(
            lang,
            "signal.strategy",
            strategy=data.get("strategy_name") or signal.get("strategy_key", "?"),
            strength=num(signal.get("strength"), 2),
        ),
        t(lang, "signal.price", price=num(signal.get("price"), price_digits)),
        *_track_record_line(data.get("track_record"), lang),
        "",
        *_plan_lines(data.get("plan"), lang, price_digits, qty_digits),
    ]
    return title, "\n".join(lines)


def _backtest(kind: str, data: dict[str, Any], lang: str) -> tuple[str, str]:
    names = {
        "strategy": data.get("strategy_name") or data.get("strategy_key", "?"),
        "symbol": data.get("symbol", "?"),
        "timeframe": data.get("timeframe", ""),
    }
    title = t(lang, f"{kind}.title", **names)
    if kind == "backtest_failed":
        return title, t(lang, "backtest_failed.body", error=data.get("error") or "-")
    m = data.get("metrics") or {}
    body = t(
        lang,
        "backtest_completed.body",
        ret=_signed(m.get("total_return_pct")),
        dd=num(m.get("max_drawdown_pct")),
        sharpe=num(m.get("sharpe")),
        trades=m.get("trades", "-"),
        win=num(m.get("win_rate_pct"), 1),
    )
    return title, body


def _security(data: dict[str, Any], lang: str) -> tuple[str, str]:
    event = data.get("event", "new_login")
    fields = {
        "ip": data.get("ip", "?"),
        "agent": (data.get("user_agent") or "?")[:80],
        "name": data.get("key_name", "?"),
        "prefix": data.get("key_prefix", "?"),
        "minutes": data.get("minutes", "?"),
    }
    return t(lang, f"security.{event}.title"), t(lang, f"security.{event}.body", **fields)


def excerpt(text: str | None, limit: int = 160) -> str:
    """One line of plain-ish text: Markdown markers and whitespace runs removed, cut at a word."""
    flat = " ".join((text or "").replace("#", " ").replace("*", "").replace("`", "").split())
    if len(flat) <= limit:
        return flat
    cut = flat[:limit].rsplit(" ", 1)[0] or flat[:limit]
    return cut + "…"


def _new_post(data: dict[str, Any], lang: str) -> tuple[str, str]:
    title = t(
        lang, "new_post.title", author=data.get("author_name", "?"), title=data.get("title", "")
    )
    lines = []
    if data.get("instrument_symbol"):
        direction = data.get("direction")
        lines.append(
            t(
                lang,
                "new_post.instrument",
                symbol=data["instrument_symbol"],
                direction=t(lang, f"direction.{direction}") if direction else "-",
            )
        )
    lines.append(data.get("excerpt") or "")
    return title, "\n".join(x for x in lines if x)


def _comment_reply(data: dict[str, Any], lang: str) -> tuple[str, str]:
    kind = "comment" if data.get("kind") == "comment" else "post"
    title = t(lang, f"comment_reply.{kind}.title", author=data.get("author_name", "?"))
    body = t(
        lang,
        "comment_reply.body",
        post=excerpt(data.get("post_title"), 60),
        excerpt=data.get("excerpt", ""),
    )
    return title, body


def _post_liked(data: dict[str, Any], lang: str) -> tuple[str, str]:
    count = int(data.get("count") or 1)
    key = "post_liked.title.one" if count == 1 else "post_liked.title.many"
    return t(lang, key, count=count), t(lang, "post_liked.body", post=data.get("post_title", ""))


def _content_hidden(data: dict[str, Any], lang: str) -> tuple[str, str]:
    kind = data.get("target_type") if data.get("target_type") in ("comment", "message") else "post"
    lines = [t(lang, "content_hidden.body", excerpt=excerpt(data.get("excerpt"), 80))]
    if data.get("reason"):
        lines.append(t(lang, "content_hidden.reason", reason=data["reason"]))
    return t(lang, f"content_hidden.{kind}.title"), "\n".join(lines)


def _price_alert(data: dict[str, Any], lang: str) -> tuple[str, str]:
    instrument = data.get("instrument") or {}
    digits = instrument.get("price_precision")
    digits = 2 if digits is None else int(digits)
    condition = data.get("condition", "above")
    value = data.get("value")
    is_pct = condition == "change_pct"
    shown_value = num(value, 2) if is_pct else num(value, digits)
    window = data.get("window_minutes")
    title = t(
        lang,
        "price_alert.title",
        symbol=instrument.get("symbol", "?"),
        condition=t(
            lang,
            f"cond.{condition}",
            value=shown_value,
            change=_signed(data.get("change_pct")),
            window=window,
        ),
    )
    bar = str(data.get("bar_time", ""))[:16].replace("T", " ")
    lines = [
        t(lang, "price_alert.price", price=num(data.get("price"), digits), bar=bar),
        t(
            lang,
            f"rule.{condition}",
            value=shown_value,
            window=window,
            previous=num(data.get("previous_close"), digits),
            reference=num(data.get("reference_close"), digits),
        ),
    ]
    if data.get("note"):
        lines.append(t(lang, "price_alert.note", note=data["note"]))
    if data.get("deactivated"):
        lines.append(t(lang, "price_alert.once"))
    return title, "\n".join(lines)


def _ai_setup(data: dict[str, Any], lang: str) -> tuple[str, str]:
    """An AI setup state change (B11): prices at the instrument's precision, the user's size on
    ARMED, the result of their take when it ends."""
    instrument = data.get("instrument") or {}
    digits = instrument.get("price_precision")
    digits = 2 if digits is None else int(digits)
    state = str(data.get("state", "ARMED"))
    side = t(lang, f"side.{data.get('direction', 'buy')}")
    symbol = instrument.get("symbol", "?")
    # contract 0.3.0: a setup without a target (gold_levels) shows its exit rule instead
    exit_label = (data.get("exit_label") or {}).get(lang) if data.get("tp") is None else None
    if data.get("event") == "sl_moved":
        # the stop away from the entry, like every stop shown (Fadi's rounding rule)
        _, new_sl, _ = round_levels(
            str(data.get("direction", "buy")), None, data.get("new_sl"), None, 10.0**-digits
        )
        lines = [t(lang, "ai_setup.new_sl", sl=num(new_sl, digits))]
        if exit_label:
            lines.append(exit_label)
        if data.get("late"):
            lines.append(t(lang, "ai_setup.late"))
        return t(lang, "ai_setup.sl_moved.title", side=side, symbol=symbol), "\n".join(lines)
    title = t(
        lang,
        f"ai_setup.{state}.title",
        side=side,
        symbol=symbol,
        entry=num(data.get("entry"), digits),
        r=_signed(data.get("realized_r")),
    )
    lines = []
    if state in ("ARMED", "ACTIVE"):
        # shown at the instrument's precision with Fadi's rule: the stop away from the entry,
        # the target toward it (never a smaller risk or a larger reward than the real levels)
        entry, sl, tp = round_levels(
            str(data.get("direction", "buy")),
            data.get("entry"),
            data.get("sl"),
            data.get("tp"),
            10.0**-digits,
        )
        if exit_label:
            lines.append(
                t(lang, "ai_setup.prices_no_tp", entry=num(entry, digits), sl=num(sl, digits))
            )
            lines.append(exit_label)
        else:
            lines.append(
                t(
                    lang,
                    "ai_setup.prices",
                    entry=num(entry, digits),
                    sl=num(sl, digits),
                    tp=num(tp, digits),
                )
            )
    if state == "ARMED":
        probability = data.get("probability")
        grade = data.get("grade")  # always null in v1 (Fadi): the line leaves it out
        # v1 runs the rules alone (contract 0.2.1): no probability reads "n/a", never "0%"
        key = "ai_setup.scores" if grade else "ai_setup.scores_no_grade"
        if exit_label:  # no target, no R multiple (the grade is left out too)
            key = "ai_setup.scores_no_tp"
            if probability is None:
                key = "ai_setup.scores_no_model_no_tp"
        elif probability is None:
            key = "ai_setup.scores_no_model"
        lines.append(
            t(
                lang,
                key,
                grade=grade,
                probability=num(probability * 100 if probability is not None else None, 0),
                r_multiple=num(data.get("r_multiple"), 1),
            )
        )
        if data.get("valid_until"):
            when = str(data["valid_until"])[11:16]
            lines.append(t(lang, "ai_setup.valid_until", time=when))
        size = data.get("size") or {}
        if "error" in size:
            lines.append(t(lang, "ai_setup.size_error"))
        elif size.get("feasible"):
            lines.append(
                t(
                    lang,
                    "ai_setup.size",
                    lots=num(size.get("lots"), 2),
                    risk=num(size.get("risk_amount"), 2),
                    currency=size.get("currency", ""),
                )
            )
        elif size:
            lines.append(t(lang, "ai_setup.size_infeasible"))
        for warning in (size.get("warnings") or [])[:2]:
            lines.append(t(lang, "ai_setup.warning", warning=warning))
        if data.get("explanation"):
            lines.append(str(data["explanation"]))
        elif data.get("explanation_status") == "unavailable":
            lines.append(t(lang, "ai_setup.explanation_unavailable"))
    if data.get("reason") and state != "ARMED":
        lines.append(t(lang, "ai_setup.reason", reason=data["reason"]))
    if data.get("pnl") is not None:
        lines.append(
            t(lang, "ai_setup.pnl", pnl=_signed(data["pnl"]), r=_signed(data.get("realized_r")))
        )
    if data.get("late"):
        lines.append(t(lang, "ai_setup.late"))
    return title, "\n".join(lines)


def _paper_trade(data: dict[str, Any], lang: str) -> tuple[str, str]:
    instrument = data.get("instrument") or {}
    digits = instrument.get("price_precision")
    digits = 2 if digits is None else int(digits)
    event = data.get("event", "order_filled")
    f = {
        "side": t(lang, f"side.{data.get('side', 'buy')}"),
        "lots": num(data.get("lots"), 2),
        "symbol": instrument.get("symbol", "?"),
    }
    title = t(lang, f"paper.{event}.title", **f) if f"paper.{event}.title" in TEXTS["en"] else ""
    if event == "order_filled":
        body = t(
            lang,
            "paper.order_filled.body",
            price=num(data.get("entry_price"), digits),
            sl=num(data.get("stop_loss"), digits),
            tp=num(data.get("take_profit"), digits),
        )
    elif event == "order_rejected":
        body = t(lang, "paper.order_rejected.body", price=num(data.get("price"), digits))
    else:
        body = t(
            lang,
            "paper.closed.body",
            price=num(data.get("close_price"), digits),
            entry=num(data.get("entry_price"), digits),
            pnl=_signed(data.get("pnl")),
        )
    return title, f"{body}\n{t(lang, 'paper.note')}"


def _apex_signal(data: dict[str, Any], lang: str) -> tuple[str, str]:
    """Personalized GOLD APEX v5.06+ signal or live open-trade lifecycle alert."""
    kind = str(data.get("event_kind") or "signal_detected")
    symbol = str(data.get("symbol") or "XAUUSD")
    pillar = str(data.get("pillar_label") or data.get("pillar") or "APEX")
    side = t(lang, f"side.{data.get('direction', 'buy')}")
    digits = int(data.get("price_digits") if data.get("price_digits") is not None else 2)

    if kind == "tp1_partial_closed":
        be_key = "apex.be_yes" if data.get("be_protected") else "apex.be_no"
        title = t(lang, "apex.tp1.title", symbol=symbol, pillar=pillar)
        body = t(
            lang,
            "apex.tp1_body",
            pct=num(data.get("closed_pct"), 0),
            sl=num(data.get("new_sl"), digits),
            be_text=t(lang, be_key),
            price=num(data.get("current_price"), digits),
        )
        return title, body

    if kind == "sl_trailed":
        title = t(lang, "apex.trail.title", symbol=symbol, pillar=pillar)
        body = t(
            lang,
            "apex.trail_body",
            sl=num(data.get("new_sl"), digits),
            locked_r=_signed(data.get("locked_r"), 2),
            price=num(data.get("current_price"), digits),
        )
        return title, body

    if kind == "be_pyramid_added":
        title = t(lang, "apex.pyramid.title", side=side, symbol=symbol, pillar=pillar)
        body = t(
            lang,
            "apex.pyramid_body",
            entry=num(data.get("entry_price"), digits),
            sl=num(data.get("sl_price"), digits),
        )
        return title, body

    if kind == "trade_closed":
        r_str = _signed(data.get("realized_r"), 2)
        title = t(lang, "apex.closed.title", side=side, symbol=symbol, r=r_str)
        body = t(
            lang,
            "apex.closed_body",
            exit_price=num(data.get("exit_price"), digits),
            entry=num(data.get("entry_price"), digits),
            r=r_str,
            reason=str(data.get("exit_reason") or "closed"),
        )
        return title, body

    # signal_detected or trade_opened: full personalized plan + Multi-TP + TreeSHAP/Explanation
    title_key = "apex.opened.title" if kind == "trade_opened" else "apex.signal.title"
    title = t(lang, title_key, side=side, symbol=symbol, pillar=pillar)

    lines: list[str] = []
    fit = data.get("personal_plan") or {}
    if fit:
        grade_raw = str(fit.get("fit_grade") or "good")
        grade_key = f"apex.grade.{grade_raw}"
        grade_txt = t(lang, grade_key) if grade_key in TEXTS["en"] else grade_raw
        pct_score = data.get("percentile_score")
        if pct_score is not None:
            lines.append(
                t(
                    lang,
                    "apex.fit_line",
                    score=fit.get("fit_score", 0),
                    grade=grade_txt,
                    pct=num(float(pct_score) * 100.0, 0),
                )
            )
        else:
            lines.append(
                t(
                    lang,
                    "apex.fit_line_rule",
                    score=fit.get("fit_score", 0),
                    grade=grade_txt,
                )
            )

    lines.append(
        t(
            lang,
            "apex.prices",
            entry=num(data.get("entry_price"), digits),
            sl=num(data.get("sl_price"), digits),
            sl_dist=num(data.get("sl_dist"), 2),
            sl_pct=num(fit.get("sl_pct_price") if fit else data.get("sl_pct_price"), 2),
        )
    )
    if data.get("sl_taper_applied") or (fit and fit.get("sl_taper_applied")):
        lines.append(t(lang, "apex.taper_note"))

    if fit:
        rec_lots = float(fit.get("recommended_lots") or 0.0)
        if rec_lots > 0:
            lines.append(
                t(
                    lang,
                    "apex.personal_lot",
                    lots=num(rec_lots, 2),
                    risk_usd=num(fit.get("effective_risk_usd"), 2),
                    risk_pct=num(fit.get("effective_risk_pct"), 2),
                )
            )
        else:
            lines.append(t(lang, "apex.personal_skip"))

    multi_tp = data.get("multi_tp") or {}
    options = multi_tp.get("options") or {}
    if options:
        rec_choice = (fit or {}).get("recommended_tp_choice") or multi_tp.get(
            "official_choice", "balanced"
        )
        rec_opt = options.get(rec_choice) or {}
        rec_label = rec_opt.get("label_ar" if lang == "ar" else "label_en") or str(rec_choice)
        lines.append(t(lang, "apex.tp_header", rec=rec_label))
        for key_name in ("conservative", "balanced", "runner"):
            opt = options.get(key_name)
            if not opt:
                continue
            label = opt.get("label_ar" if lang == "ar" else "label_en") or key_name
            tp2_px = opt.get("tp2_price")
            tp2_r = opt.get("tp2_r")
            tp2_part = (
                f" · TP2 {num(tp2_px, digits)} (+{num(tp2_r, 1)}R)"
                if tp2_px is not None and tp2_r is not None
                else ""
            )
            lines.append(
                t(
                    lang,
                    "apex.tp_line",
                    label=label,
                    tp1=num(opt.get("tp1_price"), digits),
                    tp1_r=num(opt.get("tp1_r"), 1),
                    tp2_part=tp2_part,
                )
            )

    expl = data.get("explanation_ar") if lang == "ar" else data.get("explanation_en")
    if expl:
        lines.append(t(lang, "apex.why_header"))
        lines.append(excerpt(str(expl), 280))

    warn_key = "warnings_ar" if lang == "ar" else "warnings_en"
    for w in ((fit or {}).get(warn_key) or [])[:2]:
        lines.append(t(lang, "apex.warning_line", warning=str(w)))

    return title, "\n".join(lines)


SOCIAL_RENDERERS = {
    "new_post": _new_post,
    "comment_reply": _comment_reply,
    "post_liked": _post_liked,
    "content_hidden": _content_hidden,
    "price_alert": _price_alert,
    "ai_setup": _ai_setup,
    "paper_trade": _paper_trade,
    "apex_signal": _apex_signal,
}


def _day(value: Any) -> str:
    return str(value or "")[:10]


def _subscription(event: str, data: dict[str, Any], lang: str) -> tuple[str, str]:
    f = {
        "expert": data.get("expert_name", "?"),
        "subscriber": data.get("subscriber_name", "?"),
        "plan": data.get("plan_name", ""),
        "price": num(data.get("price"), 2),
        "currency": data.get("currency", ""),
        "interval": t(lang, f"interval.{data.get('interval', 'month')}"),
        "date": _day(data.get("period_end")),
        "invoice": data.get("invoice_number", ""),
        "amount": num(data.get("amount"), 2),
        "reason": data.get("reason", ""),
        "grace": str(data.get("grace_end") or "")[:16].replace("T", " "),
        "days": data.get("trial_days", 0),
    }
    if event == "subscription_started":
        body = t(
            lang,
            "subscription_started.trial" if data.get("trial") else "subscription_started.paid",
            **f,
        )
    elif event == "subscription_renewed":
        body = t(lang, "subscription_renewed.body", **f)
    elif event == "subscription_payment_failed":
        body = t(lang, "subscription_payment_failed.body", **f)
    elif event == "subscription_canceled":
        reason = str(data.get("reason") or "period_end").split(":", 1)[0]
        body = t(lang, f"subscription_canceled.{reason}", **f)
    else:  # new_subscriber
        body = t(
            lang, "new_subscriber.trial" if data.get("trial_days") else "new_subscriber.paid", **f
        )
    return t(lang, f"{event}.title", **f), body


def _chat(data: dict[str, Any], lang: str) -> tuple[str, str]:
    count = int(data.get("count") or 1)
    key = "chat_message.title.one" if count == 1 else "chat_message.title.many"
    return t(lang, key, sender=data.get("sender_name", "?"), count=count), data.get("excerpt", "")


SUBSCRIPTION_EVENTS = (
    "subscription_started",
    "subscription_renewed",
    "subscription_payment_failed",
    "subscription_canceled",
    "new_subscriber",
)


def inbox(event: str, data: dict[str, Any], lang: str) -> tuple[str, str]:
    """Plain-text title and body (the inbox, and the base of every channel)."""
    if event == "signal":
        return _signal(data, lang)
    if event in ("backtest_completed", "backtest_failed"):
        return _backtest(event, data, lang)
    if event == "security":
        return _security(data, lang)
    if event in SOCIAL_RENDERERS:
        return SOCIAL_RENDERERS[event](data, lang)
    if event in SUBSCRIPTION_EVENTS:
        return _subscription(event, data, lang)
    if event == "chat_message":
        return _chat(data, lang)
    if data.get("test"):
        channel = CHANNEL_NAMES.get(lang, CHANNEL_NAMES["en"]).get(data.get("channel"), "")
        return t(lang, "test.title"), t(lang, "test.body", channel=channel)
    return str(data.get("title") or "")[:200], str(data.get("body") or "")


# --- channels --------------------------------------------------------------------------------


def telegram(title: str, body: str) -> str:
    """HTML parse mode: title in bold, everything escaped."""
    return f"<b>{html.escape(title)}</b>\n{html.escape(body)}"


def email(title: str, body: str, lang: str) -> tuple[str, str, str]:
    """(subject, plain text, HTML). Arabic is laid out right-to-left."""
    footer = t(lang, "email.footer")
    text = f"{body}\n\n--\n{footer}\n"
    direction = "rtl" if lang == "ar" else "ltr"
    align = "right" if lang == "ar" else "left"
    paragraphs = "".join(
        f'<p style="margin:0 0 8px">{html.escape(line) or "&nbsp;"}</p>'
        for line in body.split("\n")
    )
    page = (
        f'<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title></head>"
        f'<body dir="{direction}" style="font-family:Tahoma,Arial,sans-serif;'
        f'text-align:{align};color:#1f2933">'
        f'<h2 style="margin:0 0 12px">{html.escape(title)}</h2>{paragraphs}'
        f'<hr><p style="color:#7b8794;font-size:12px">{html.escape(footer)}</p>'
        "</body></html>"
    )
    return title, text, page


def deep_link(event: str, data: dict[str, Any], notification_id: str) -> dict[str, str]:
    """FCM ``data`` (strings only): where the app opens."""
    out = {"notification_id": notification_id, "type": event}
    if event == "signal":
        out.update(screen="signal", signal_id=str((data.get("signal") or {}).get("id", "")))
    elif event in ("backtest_completed", "backtest_failed"):
        out.update(screen="backtest", backtest_id=str(data.get("backtest_id", "")))
    elif event == "security":
        out.update(screen="security")
    elif event in ("new_post", "post_liked", "comment_reply", "content_hidden"):
        out.update(screen="post", post_id=str(data.get("post_id", "")))
        if data.get("comment_id"):
            out["comment_id"] = str(data["comment_id"])
    elif event == "chat_message":
        out.update(screen="chat", conversation_id=str(data.get("conversation_id", "")))
    elif event == "new_subscriber":
        out.update(screen="earnings", subscription_id=str(data.get("subscription_id", "")))
    elif event in SUBSCRIPTION_EVENTS:
        out.update(screen="subscription", subscription_id=str(data.get("subscription_id", "")))
    elif event == "ai_setup":
        out.update(
            screen="ai_setup",
            setup_id=str(data.get("setup_id", "")),
            state=str(data.get("state", "")),
            instrument_id=str((data.get("instrument") or {}).get("id", "")),
        )
    elif event == "paper_trade":
        out.update(
            screen="paper_trade",
            paper_event=str(data.get("event", "")),
            position_id=str(data.get("position_id") or ""),
            order_id=str(data.get("order_id") or ""),
        )
    elif event == "price_alert":
        out.update(
            screen="price_alert",
            alert_id=str(data.get("alert_id", "")),
            instrument_id=str((data.get("instrument") or {}).get("id", "")),
        )
    elif event == "apex_signal":
        out.update(
            screen="apex_signal",
            setup_id=str(data.get("setup_id", "")),
            event_kind=str(data.get("event_kind", "signal_detected")),
            symbol=str(data.get("symbol", "XAUUSD")),
        )
    else:
        out.update(screen="notifications")
    return out


def push(title: str, body: str) -> tuple[str, str]:
    """Short title/body: as many whole lines of the body as fit (never a cut number)."""
    parts: list[str] = []
    for line in (x for x in body.split("\n") if x):
        if len(" · ".join([*parts, line])) > PUSH_BODY_MAX:
            break
        parts.append(line)
    short = " · ".join(parts) or body[:PUSH_BODY_MAX]
    return title[:120], short


def digest(titles: list[str], lang: str, limit: int = 20) -> tuple[str, str]:
    lines = [t(lang, "digest.intro"), *(f"• {x}" for x in titles[:limit])]
    if len(titles) > limit:
        lines.append(t(lang, "digest.more", count=len(titles) - limit))
    return t(lang, "digest.title", count=len(titles)), "\n".join(lines)
