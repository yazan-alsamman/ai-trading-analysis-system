"""A6: the check of a narrative text against its payload and outline (step E6, decision 79).

Rejected: a number that is not a payload number after rounding (percent and plain forms accepted),
Eastern Arabic digits, a forbidden phrase, a trader type not in the payload, a missing section, a
missing band, a missing closing sentence, a what-if without its estimate phrase, a missing withheld
sentence, and (withheld outcome only) a stated final score, band or grade.
"""

from __future__ import annotations

import re

NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
EASTERN = re.compile(r"[\u0660-\u0669\u06f0-\u06f9]")
DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u0640]")
ARABIC_WORD = re.compile(r"[\u0621-\u064a]+")
PREFIXES = ("و", "ف", "ب", "ل", "ك")


def normalise(text: str) -> str:
    """Lower case, no Arabic diacritics or tatweel, one space between words."""
    return " ".join(DIACRITICS.sub("", text).lower().split())


def numbers_in(text: str) -> list[tuple[float, int]]:
    """(value, decimals written) of every number in the text; signs are ignored."""
    out = []
    for m in NUMBER.finditer(text):
        s = m.group().replace(",", "")
        out.append((float(s), len(s.split(".")[1]) if "." in s else 0))
    return out


def payload_numbers(obj, key: str = "") -> list[tuple[float, str]]:
    """(value, key) of every number in the payload (booleans and strings are not numbers)."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += payload_numbers(v, k)
    elif isinstance(obj, list):
        for v in obj:
            out += payload_numbers(v, key)
    elif isinstance(obj, int | float) and not isinstance(obj, bool):
        out.append((abs(float(obj)), key))
    return out


def matches(value: float, decimals: int, x: float, key: str, tolerance: float) -> bool:
    limit = 0.5 * 10.0**-decimals + tolerance
    forms = [x]
    if x <= 1:
        forms.append(100.0 * x)
    if key.endswith("_pct"):
        forms.append(x / 100.0)
    return any(abs(value - f) <= limit for f in forms)


def known(value: float, decimals: int, allowed: list[tuple[float, str]], tolerance: float) -> bool:
    return any(matches(value, decimals, x, k, tolerance) for x, k in allowed)


def _arabic_tokens(text: str) -> set[str]:
    out = set()
    for word in ARABIC_WORD.findall(text):
        forms = {word}
        if word.startswith(PREFIXES):
            forms.add(word[1:])
        for f in list(forms):
            if f.startswith("ال"):
                forms.add(f[2:])
            if f.startswith("ل") and f[1:].startswith("ل"):
                forms.add(f[2:])
        out |= forms
    return out


def type_names_found(text: str, lang: str, cfg: dict) -> set[str]:
    norm = normalise(text)
    found = set()
    tokens = _arabic_tokens(norm) if lang == "ar" else set()
    for key, t in cfg["types"].items():
        for word in t[f"check_{lang}"]:
            if lang == "ar" and word in tokens:
                found.add(key)
            if lang == "en" and re.search(rf"\b{re.escape(word)}\b", norm):
                found.add(key)
    return found


def allowed_types(payload: dict) -> set[str]:
    tt = payload["trader_type"]
    out = {t["type"] for t in tt["top"]}
    change = tt["style_change"]
    out |= {change[k] for k in ("early_type", "recent_type") if change.get(k)}
    return out


def _phrase_hit(norm: str, phrase: str) -> bool:
    if phrase.startswith("re:"):
        return re.search(phrase[3:], norm) is not None
    return normalise(phrase) in norm


def _sections(text: str, headings: list[str]) -> list[str]:
    def clean(line: str) -> str:
        return normalise(line.strip().strip("#*:_ ").strip())

    lines = [clean(x) for x in text.splitlines()]
    missing, position = [], -1
    for h in headings:
        hits = [i for i, x in enumerate(lines) if x == normalise(h)]
        later = [i for i in hits if i > position]
        if not later:
            missing.append(h)
        else:
            position = later[0]
    return missing


def check(text: str, payload: dict, outline, cfg: dict) -> list[str]:
    """The reasons the text is rejected; empty when it passes."""
    lang, c = outline.lang, cfg["check"]
    T = cfg["text"][lang]
    norm = normalise(text)
    reasons = []
    if c["eastern_digits_rejected"] and EASTERN.search(text):
        reasons.append("eastern_digits")
    allowed = payload_numbers(payload)
    for value, decimals in numbers_in(text):
        if not known(value, decimals, allowed, c["tolerance"]):
            reasons.append(f"number_not_in_payload: {value:g}")
    for phrase in c["forbidden"][lang]:
        if _phrase_hit(norm, phrase):
            reasons.append(f"forbidden_phrase: {phrase}")
    for name in sorted(type_names_found(text, lang, cfg) - allowed_types(payload)):
        reasons.append(f"unknown_type: {name}")
    for h in _sections(text, outline.headings):
        reasons.append(f"missing_section: {h}")
    sc = payload["scores"]
    if sc["status"] == "scored" and sc["band"]:
        written = numbers_in(text)
        for edge in sc["band"]:
            if not any(matches(v, d, abs(edge), "", c["tolerance"]) for v, d in written):
                reasons.append("missing_band")
                break
    if normalise(T["closing"]) not in norm:
        reasons.append("missing_closing")
    if any(normalise(m) in norm for m in c["what_if_mentions"][lang]) and not (
        normalise(T["hindsight_phrase"]) in norm or normalise(T["estimate_phrase"]) in norm
    ):
        reasons.append("missing_estimate_note")
    if sc["status"] == "withheld":
        if normalise(T["withheld"]) not in norm:
            reasons.append("missing_withheld_sentence")
        for phrase in c["forbidden"][f"withheld_{lang}"]:
            if _phrase_hit(norm, phrase):
                reasons.append(f"withheld_score_stated: {phrase}")
    return reasons
