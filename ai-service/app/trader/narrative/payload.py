"""A1: the facts payload, a small JSON built only from the v3 report (step E6).

Built by whitelist: only the fields named here are copied, each rounded as the config says. It
never holds the account number (masked or not), names, broker, server, file name, comments,
trade ids, prices, timestamps or raw trades: the period is reduced to a length in days.
"""

from __future__ import annotations

from datetime import date


def _r(value, digits: int):
    if value is None:
        return None
    out = round(float(value), digits)
    return int(out) if digits == 0 else out


def _pct(fraction, digits: int):
    return None if fraction is None else _r(100.0 * float(fraction), digits)


def period_days(period: dict | None) -> int | None:
    """Calendar days from the first to the last deal, both included."""
    try:
        first = date.fromisoformat(str(period["first_deal"])[:10])
        last = date.fromisoformat(str(period["last_deal"])[:10])
    except (KeyError, TypeError, ValueError):
        return None
    return (last - first).days + 1


def _scores(s: dict, rd: dict) -> dict:
    rule, outcome, final = s["rule_score"], s["outcome_score"], s["final_score"]
    band = final.get("band") or {}
    has_band = band.get("low") is not None and band.get("high") is not None
    if outcome["status"] == "withheld":
        status = "withheld"
    elif final["status"] == "scored":
        status = "scored"
    else:
        status = "not_scored"
    out = {
        "status": status,
        "reason": final["reason"],
        "rule": _r(rule["total"], rd["score"]),
        "rule_confidence": rule["confidence"],
    }
    if status == "scored":
        out |= {
            "final": _r(final["value"], rd["score"]),
            "band": [_r(band["low"], rd["score"]), _r(band["high"], rd["score"])]
            if has_band
            else None,
            "grade": final["grade"],
            "outcome": _r(outcome["value"], rd["score"]),
            "confidence": s["confidence"],
        }
    if status == "withheld":
        out["price_coverage_pct"] = _pct(outcome.get("price_coverage"), rd["percent"])
    return out


def _trader_type(tt: dict, rd: dict) -> dict:
    out = {"status": tt["status"], "unclear": tt["unclear"],
           "unclear_reasons": list(tt["unclear_reasons"]),
           "prices_unavailable": "note" in tt, "top": []}  # fmt: skip
    if tt["status"] == "classified":
        ranked = sorted(tt["probabilities"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        out["top"] = [
            {"type": k, "probability_pct": _r(100 * v, rd["probability"])} for k, v in ranked
        ]
    change = tt.get("style_change") or {}
    out["style_change"] = {"status": change.get("status")}
    if change.get("status") == "detected":
        out["style_change"] |= {"early_type": change["early"]["top_type"],
                                "recent_type": change["recent"]["top_type"]}  # fmt: skip
    return out


def _item(w: dict, rd: dict) -> dict:
    out = {"kind": w["kind"], "tier": w["tier"], "advice_key": w["advice_key"], "title": w["title"]}
    ev = w["evidence"]
    if w["kind"] == "model":
        return out | {
            "feature": ev["group"],
            "outcome_score_points": _r(ev["outcome_score_points"], rd["points"]),
        }
    statuses = [v["status"] for v in w.get("validation_status") or []]
    skip = (w.get("what_if") or {}).get("skip")
    out |= {
        "segment": w["id"].split(":", 1)[1] if w["kind"] == "segment" else None,
        "detectors": list(w["detectors"]),
        "trades": ev["trades"],
        "net_pnl": _r(ev["net_pnl"], rd["money"]),
        "share_of_start_pct": _pct(ev["net_pnl_share_of_start"], rd["percent"]),
        "validation_status": statuses,
        "possible_sign": any(s != "validated" for s in statuses),
        "skip_what_if": None
        if not skip
        else {
            "balance_before": _r(skip["final_balance_before"], rd["money"]),
            "balance_after": _r(skip["final_balance_after"], rd["money"]),
        },  # fmt: skip
    }
    return out


def _what_if(w: dict, params: dict, rd: dict) -> dict:
    out = {"rule": w["rule"], "advice_key": w["advice_key"], "status": w["status"],
           **params.get(w["rule"], {})}  # fmt: skip
    if w["status"] == "computed":
        out |= {
            "net_pnl_before": _r(w["net_pnl_before"], rd["money"]),
            "net_pnl_after": _r(w["net_pnl_after"], rd["money"]),
            "max_drawdown_before_pct": _pct(w["max_drawdown_before"], rd["percent"]),
            "max_drawdown_after_pct": _pct(w["max_drawdown_after"], rd["percent"]),
        }
    return out


def build(report: dict, cfg: dict) -> dict:
    """The payload. ``report`` is read, never changed."""
    rd, th = cfg["rounding"], cfg["thresholds"]
    s = report["scores"]
    rule = s["rule_score"]
    axes = rule.get("axes") or {}
    lost = [p for p in rule.get("points_lost") or [] if not p["feature"].startswith("cap:")]
    lost = sorted(
        (p for p in lost if p["points_lost"] > 0), key=lambda p: (-p["points_lost"], p["feature"])
    )[: th["max_points_lost"]]
    wp = report["weak_points"]
    return {
        "history": {
            "closed_trades": rule["trades"],
            "period_days": period_days(report.get("input_summary", {}).get("period")),
            "currency": report.get("input_summary", {}).get("currency"),
        },
        "thresholds": {
            "min_trades": th["min_trades"],
            "low_confidence_below": th["low_confidence_below"],
        },  # fmt: skip
        "scores": _scores(s, rd),
        "rule_axes": {
            k: _r(v["score"], rd["score"]) for k, v in axes.items() if v.get("score") is not None
        },  # fmt: skip
        "points_lost": [
            {
                "feature": p["feature"],
                "axis": p["axis"],
                "points_lost": _r(p["points_lost"], rd["points"]),
            }
            for p in lost
        ],  # fmt: skip
        "trader_type": _trader_type(report["trader_type"], rd),
        "detectors": [
            {
                "name": k,
                "fired": bool(v["flag"]),
                "assessed": v.get("reason") is None,
                "validation_status": v["validation_status"],
            }
            for k, v in report["detectors"].items()
        ],  # fmt: skip
        "weak_points": {
            "status": wp.get("status"),
            "items": [_item(w, rd) for w in wp.get("items") or []],
        },
        "what_if": [_what_if(w, cfg["what_if_params"], rd) for w in report["what_if"]],
    }
