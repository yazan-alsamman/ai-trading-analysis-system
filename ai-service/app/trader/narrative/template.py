"""A2, A3 and A7: the outline (which strengths, weaknesses and actions, and which sentences) and the
deterministic template text built from it, in English or Arabic (step E6).

The same outline is given to the language model, so the model and the template follow one set of
rules. Every number in the text comes from the payload, printed as the payload holds it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Outline:
    lang: str
    headings: list[str]
    summary: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    required: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"headings": self.headings, "summary": self.summary, "strengths": self.strengths,
                "weaknesses": self.weaknesses, "actions": self.actions,
                "required_sentences": self.required}  # fmt: skip


def num(x) -> str:
    """A payload number as written: whole floats without '.0'."""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def type_name(cfg: dict, key: str, lang: str) -> str:
    return cfg["types"][key][lang]


def _segment_fill(cfg: dict, lang: str, segment: str | None) -> dict:
    fill = {}
    if segment and segment.startswith("session:"):
        fill["session"] = cfg["sessions"][lang][segment.split(":", 1)[1]]
    if segment and segment.startswith("weekday:"):
        fill["weekday"] = cfg["weekdays"][lang][segment.split(":", 1)[1]]
    return fill


def _entry(cfg: dict, key: str) -> dict:
    if key.startswith(("rule_", "model_")):
        return cfg["features"][key.split("_", 1)[1]]
    return cfg["advice"][key]


def label(cfg: dict, key: str, lang: str, fill: dict) -> str:
    return _entry(cfg, key)[f"label_{lang}"].format(**fill)


def advice(cfg: dict, key: str, lang: str, fill: dict) -> str:
    return _entry(cfg, key)[lang].format(**fill)


def _summary(o: Outline, p: dict, cfg: dict, T: dict) -> None:
    sc, h, th = p["scores"], p["history"], p["thresholds"]
    n, days = h["closed_trades"], h["period_days"]
    if n < th["min_trades"]:
        o.summary.append(T["under_min"].format(trades=num(n), min_trades=num(th["min_trades"])))
        o.rules.append("A3.under_min")
    elif sc["status"] == "withheld":
        o.summary.append(T["withheld"])
        o.required.append(T["withheld"])
        o.rules.append("A3.withheld")
        if sc["rule"] is not None:
            o.summary.append(T["withheld_rule"].format(rule=num(sc["rule"])))
    elif sc["status"] == "scored":
        o.summary.append(T["final"].format(final=num(sc["final"]), grade=sc["grade"]))
        if sc["band"]:
            o.summary.append(T["band"].format(low=num(sc["band"][0]), high=num(sc["band"][1])))
            o.rules.append("A3.band")
        else:
            o.summary.append(T["no_band"])
            o.rules.append("A3.no_band")
        o.summary.append(T["parts"].format(rule=num(sc["rule"]), outcome=num(sc["outcome"])))
    elif sc["rule"] is not None:
        o.summary.append(T["withheld_rule"].format(rule=num(sc["rule"])))
    if n >= th["min_trades"] and days is not None:
        o.summary.append(T["history"].format(trades=num(n), days=num(days)))
    if th["min_trades"] <= n < th["low_confidence_below"]:
        o.summary.append(T["low_confidence"].format(trades=num(n)))
        o.rules.append("A3.low_confidence")
    _type(o, p, cfg, T)


def _type(o: Outline, p: dict, cfg: dict, T: dict) -> None:
    tt, lang = p["trader_type"], o.lang
    if tt["status"] != "classified":
        o.summary.append(
            T["type_insufficient"].format(min_trades=num(p["thresholds"]["min_trades"]))
        )
        o.rules.append("A3.type_insufficient")
        return
    top = tt["top"]
    t1, p1 = type_name(cfg, top[0]["type"], lang), num(top[0]["probability_pct"])
    pair = {top[0]["type"], top[1]["type"]}
    below = top[0]["probability_pct"] < 100 * cfg["thresholds"]["family_top_below"]
    if tt["unclear"]:
        t2, p2 = type_name(cfg, top[1]["type"], lang), num(top[1]["probability_pct"])
        o.summary.append(T["type_mixed"].format(t1=t1, p1=p1, t2=t2, p2=p2))
        o.rules.append("A3.mixed")
    elif below and pair == set(cfg["families"]["cautious"]):
        o.summary.append(T["type_family_cautious"].format(t1=t1))
        o.rules.append("A3.family_cautious")
    elif below and pair == set(cfg["families"]["unplanned"]):
        o.summary.append(T["type_family_unplanned"].format(t1=t1))
        o.rules.append("A3.family_unplanned")
    else:
        o.summary.append(T["type_one"].format(t1=t1, p1=p1))
        o.rules.append("A3.type_one")
    if tt["prices_unavailable"]:
        o.summary.append(T["type_no_prices"])
        o.rules.append("A3.type_no_prices")
    change = tt["style_change"]
    if change["status"] == "detected":
        o.summary.append(
            T["style_change"].format(
                recent=type_name(cfg, change["recent_type"], lang),
                early=type_name(cfg, change["early_type"], lang),
            )
        )
        o.rules.append("A3.style_change")


def _strengths(o: Outline, p: dict, cfg: dict, T: dict) -> None:
    th, lang = cfg["thresholds"], o.lang
    axes = [(k, v) for k, v in p["rule_axes"].items() if v >= th["strength_axis_min"]]
    for k, v in sorted(axes, key=lambda kv: -kv[1])[: th["max_strengths"]]:
        o.strengths.append(T["strength_axis"].format(axis=cfg["axes"][lang][k], score=num(v)))
        o.rules.append("A2.strength_axis")
    for d in p["detectors"]:
        if len(o.strengths) >= th["max_strengths"]:
            break
        if d["validation_status"] == cfg["strengths"]["detector_status"] and d["assessed"] \
                and not d["fired"]:  # fmt: skip
            o.strengths.append(
                T["strength_detector"].format(label=cfg["detectors"][lang][d["name"]])
            )
            o.rules.append("A2.strength_detector")
    if not o.strengths:
        o.strengths.append(T["no_strengths"])
        o.rules.append("A2.no_strengths")


def _weakness_line(w: dict, p: dict, cfg: dict, T: dict, lang: str) -> str:
    if w["kind"] == "model":
        o_label = label(cfg, w["advice_key"], lang, {})
        return T["weakness_model"].format(label=o_label, points=num(w["outcome_score_points"]))
    fill = _segment_fill(cfg, lang, w["segment"])
    parts = []
    values = {"label": label(cfg, w["advice_key"], lang, fill), "trades": num(w["trades"]),
              "net": num(w["net_pnl"]), "currency": p["history"]["currency"] or ""}  # fmt: skip
    if w["share_of_start_pct"] is None:
        parts.append(T["weakness_money_no_share"].format(**values))
    else:
        parts.append(T["weakness_money"].format(share=num(w["share_of_start_pct"]), **values))
    if w["possible_sign"]:
        parts.append(T["possible_sign"])
    if w["skip_what_if"]:
        s = w["skip_what_if"]
        parts.append(T["weakness_skip"].format(after=num(s["balance_after"]),
                                               before=num(s["balance_before"])))  # fmt: skip
    return " ".join(parts)


def _weaknesses_and_actions(o: Outline, p: dict, cfg: dict, T: dict) -> None:
    th, lang = cfg["thresholds"], o.lang
    wp = p["weak_points"]
    chosen = []
    if p["history"]["closed_trades"] < p["thresholds"]["min_trades"] or wp["status"] != "assessed":
        o.weaknesses.append(T["weaknesses_not_assessed"].format(
            min_trades=num(p["thresholds"]["min_trades"])))  # fmt: skip
        o.rules.append("A2.weaknesses_not_assessed")
    else:
        chosen = wp["items"][: th["max_weaknesses"]]
        for w in chosen:
            o.weaknesses.append(_weakness_line(w, p, cfg, T, lang))
            o.rules.append("A2.weakness_" + w["kind"])
            if w.get("possible_sign"):
                o.rules.append("A3.possible_sign")
            if w.get("skip_what_if"):
                o.rules.append("A3.hindsight")
        if not chosen:
            o.weaknesses.append(T["no_weaknesses"])
            o.rules.append("A2.no_weaknesses")
    seen = set()
    for w in chosen:
        text = advice(cfg, w["advice_key"], lang, _segment_fill(cfg, lang, w.get("segment")))
        if text not in seen and len(o.actions) < th["max_actions"]:
            seen.add(text)
            o.actions.append(text)
            o.rules.append("A2.action_advice")
    for w in p["what_if"]:
        if len(o.actions) >= th["max_actions"]:
            break
        before, after = w.get("max_drawdown_before_pct"), w.get("max_drawdown_after_pct")
        if w["status"] == "computed" and None not in (before, after) and after < before:
            fill = {k: num(w[k]) for k in ("risk_pct", "minutes") if k in w}
            o.actions.append(
                T["action_whatif"].format(
                    advice=advice(cfg, w["advice_key"], lang, fill),
                    after=num(w["max_drawdown_after_pct"]),
                    before=num(w["max_drawdown_before_pct"]),
                )
            )
            o.rules.append("A2.action_whatif")
            o.rules.append("A3.whatif_estimate")
    if not o.actions:
        o.actions.append(T["no_actions"])
        o.rules.append("A2.no_actions")


def outline(payload: dict, lang: str, cfg: dict) -> Outline:
    T = cfg["text"][lang]
    o = Outline(lang, [T["heading_summary"], T["heading_strengths"], T["heading_weaknesses"],
                       T["heading_actions"]])  # fmt: skip
    _summary(o, payload, cfg, T)
    _strengths(o, payload, cfg, T)
    _weaknesses_and_actions(o, payload, cfg, T)
    o.required.append(T["closing"])
    o.rules.append("A3.closing")
    return o


def render(o: Outline) -> str:
    """The template text: four headed sections, items as '- ' lines, the closing line last."""
    blocks = [f"{o.headings[0]}\n{' '.join(o.summary)}"]
    for heading, items in zip(o.headings[1:], (o.strengths, o.weaknesses, o.actions), strict=True):
        blocks.append(heading + "\n" + "\n".join(f"- {x}" for x in items))
    blocks.append(o.required[-1])
    return "\n\n".join(blocks)
