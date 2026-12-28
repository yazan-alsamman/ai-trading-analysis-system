"""Signal BS Detector, the deterministic part (docs/signal-detector.md): the rule-based parser,
the grounding check of a model's extraction, and the audit (score, flags, bilingual text).

A port of Elias's ``web/src/domain/signalDetector.ts`` (branch ``e/signal-detector``): the same
rules, weights, regular expressions and wording, so the web, the mobile app and the backend give
the same answer for the same message. Pure: no database, no network, no model. Every number in
the score, the flags and the explanation is computed here; the model only copies prices and
phrases out of the message (``service.py``), and anything it returns that the message does not
contain is refused.

XAU/USD point scale: 1.00 USD price move = 100 points (10 pips; 1 point = 0.01 USD).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Literal

SIGNAL_MAX_CHARS = 800
POINT_USD = 0.01
POINTS_PER_USD = 100
PIPS_PER_USD = 10

Direction = Literal["BUY", "SELL", "UNKNOWN"]
Verdict = Literal["PROFESSIONAL_SETUP", "HIGH_RISK_CAUTION", "LIKELY_BS_TRAP"]
Severity = Literal["critical", "high", "warning", "info"]
EntrySource = Literal["entry", "zone", "live"]


@dataclass(frozen=True)
class Rules:
    """The deterministic rules and weights, in one place for the audit, the docs and tests."""

    missing_stop_loss: int = 40
    inverted_levels: int = 50
    rr_trap: int = 35
    wide_stop_loss: int = 20
    stale_entry: int = 25
    hype_phrase: int = 10
    hype_phrase_max: int = 30
    pure_advertisement: int = 45
    rr_trap_below: float = 1
    wide_stop_loss_above_points: int = 500
    stale_entry_above_usd: int = 15
    stale_entry_above_points: int = 1500
    professional_from: int = 75
    high_risk_from: int = 45


RULES = Rules()


@dataclass(frozen=True)
class Extraction:
    """Stage 1: the signal's fields, from the model or the rule parser."""

    symbol: str | None
    direction: Direction
    entry_price: float | None
    entry_zone: tuple[float, float] | None
    stop_loss: float | None
    take_profits: list[float] = field(default_factory=list)
    has_open_or_trailing_sl: bool = False
    hype_phrases: list[str] = field(default_factory=list)
    is_pure_advertisement: bool = False


@dataclass(frozen=True)
class Flag:
    code: str
    severity: Severity
    penalty: int  # points off the 100-point score (0 for information or past the hype cap)
    title: dict[str, str]
    en: str
    ar: str


@dataclass(frozen=True)
class Metrics:
    entry_reference: float | None  # entry_price, the middle of entry_zone, or the live price
    entry_source: EntrySource | None
    sl_points: float | None  # |entry - stop| in points
    tp1_points: float | None  # |entry - first target| in points
    risk_reward_ratio: float | None  # tp1_points / sl_points; None when unknown or inverted
    risk_reward_formatted: str | None  # "1 : 3.00"
    live_price: float | None
    live_price_deviation: float | None  # entry reference - live price, USD
    live_price_deviation_points: float | None


@dataclass(frozen=True)
class Audit:
    extraction: Extraction
    metrics: Metrics
    flags: list[Flag]
    credibility_score: int
    verdict: Verdict
    explanation: dict[str, str]


# --- text ----------------------------------------------------------------------------------------

_DIGITS = {
    **{chr(0x0660 + i): str(i) for i in range(10)},  # Arabic-Indic
    **{chr(0x06F0 + i): str(i) for i in range(10)},  # Extended Arabic-Indic (Persian)
}
_DIGITS_RE = re.compile("[\u0660-\u0669\u06f0-\u06f9]")
_THOUSANDS_RE = re.compile(r"(\d),(?=\d{3}(?!\d))")

# JavaScript's \b and \d are ASCII; Python's are Unicode. These keep the TypeScript behaviour.
_AW = "[A-Za-z0-9_]"  # an ASCII word character
_L = r"[^\W\d_]"  # any Unicode letter (\p{L})
_LD = r"[^\W_]"  # any Unicode letter or digit


def normalise_text(text: str) -> str:
    """Western digits, ``.`` decimals, ``%`` percent, no thousands separators."""
    text = _DIGITS_RE.sub(lambda m: _DIGITS[m.group(0)], text)
    text = text.replace("\u066b", ".").replace("\u066a", "%")
    return _THOUSANDS_RE.sub(r"\1", text)


_GOLD_ALIAS_RE = re.compile(r"(?:xau\s*/?\s*usd|gold|(?:ال)?ذهب|(?:ال)?دهب)", re.IGNORECASE)
_PAIR_RE = re.compile(r"([A-Z]{3})\s*/?\s*([A-Z]{3})")


def normalize_symbol(symbol: str | None) -> str | None:
    """Gold aliases (Gold, XAU/USD, XAUUSD, الذهب, ذهب) become ``XAUUSD``."""
    if symbol is None:
        return None
    trimmed = symbol.strip()
    if not trimmed:
        return None
    if _GOLD_ALIAS_RE.fullmatch(trimmed):
        return "XAUUSD"
    pair = _PAIR_RE.fullmatch(trimmed.upper())
    return f"{pair.group(1)}{pair.group(2)}" if pair else trimmed.upper()


def _word(body: str) -> str:
    """Word boundaries that also work for Arabic."""
    return f"(?<!{_LD})(?:{body})(?!{_L})"


_KEYWORDS: list[tuple[str, str]] = [
    ("BUY", _word("buy|long|(?:ال)?شراء|شرا|اشتري")),
    ("SELL", _word("sell|short|(?:ال)?بيع|بع")),
    ("ENTRY", f"{_word(r'entry|enter|(?:سعر\s+)?(?:ال)?دخول')}|@"),
    ("SL", _word(r"s/l|sl|stop\s*loss|stoploss|stop|(?:ال)?ستوب|وقف\s+(?:ال)?خسارة|(?:ال)?وقف")),
    (
        "TP",
        _word(r"tp|t/p|take\s*profit|target|(?:ال)?هدف|(?:ال)?أهداف|(?:ال)?اهداف|تيك")
        + r"(?:\s*[1-9](?![\d.]))?(?:\s*(?:(?:ال)?(?:أول|اول|ثاني|ثالث|رابع)))?",
    ),
]
_KEYWORD_RE = re.compile("|".join(f"({body})" for _, body in _KEYWORDS), re.IGNORECASE)

# A number that is a price: not a percentage, a multiplier, a distance or part of a time.
_NUMBER_RE = re.compile(
    rf"(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])"
    rf"(?!\s*(?:%|x(?!{_AW})|pips?(?!{_AW})|points?(?!{_AW})|pts(?!{_AW})|نقطة|نقاط|بيب))",
    re.IGNORECASE,
)
_TIME_RE = re.compile(rf"(?<!{_AW})\d{{1,2}}:\d{{2}}(?!{_AW})")


@dataclass(frozen=True)
class _Num:
    value: float
    index: int
    end: int


def _numbers(text: str) -> list[_Num]:
    cleaned = _TIME_RE.sub(lambda m: " " * len(m.group(0)), text)
    return [_Num(float(m.group(1)), m.start(), m.end()) for m in _NUMBER_RE.finditer(cleaned)]


def prices_in_text(text: str) -> list[float]:
    """Every number written in the message, as prices (to check the model invented none)."""
    return [n.value for n in _numbers(normalise_text(text))]


HYPE_PHRASES = [
    "double your account", "join vip", "join now", "sure shot", "sureshot", "zero risk",
    "zero-risk", "risk free", "risk-free", "no risk", "easy money", "huge profit", "don't miss",
    "dont miss", "last chance", "guaranteed", "guarantee", "insider", "100%", "x10", "10x", "vip",
    "مضمونة 100%", "مضمون 100%", "دبل حسابك", "ضاعف حسابك", "مضاعفة الحساب", "بدون انعكاس",
    "بلا انعكاس", "ربح مضمون", "مضمونة", "مضمون", "بدون مخاطرة", "صفقة العمر", "فرصة لا تعوض",
    "أرباح خيالية", "ارباح خيالية", "اشترك", "انضم",
]  # fmt: skip
_AD_MARKERS_RE = re.compile(
    r"vip|join|subscribe|t\.me|telegram|channel|link|اشترك|انضم|قناة|رابط", re.IGNORECASE
)
_OPEN_SL_RE = re.compile(
    "|".join(
        [
            r"sl\s*[:\-]?\s*open",
            r"open\s*sl",
            r"no\s*(?:sl|stop)",
            r"without\s*(?:sl|stop)",
            "trailing",
            r"sl\s*[:\-]?\s*(?:none|no)",
            r"بدون\s*(?:ستوب|وقف)",
            r"(?:ال)?ستوب\s*مفتوح",
            r"وقف\s*مفتوح",
            "تريلينغ",
            "تريلنج",
            r"بلا\s*ستوب",
        ]
    ),  # fmt: skip
    re.IGNORECASE,
)
_LATIN_START = re.compile("^[a-z]")
_LATIN = re.compile("[a-z]")


def _hype_in(text: str) -> list[str]:
    """Hype phrases in order of appearance, each once, longest first ("join vip" is not also
    "vip")."""
    lower = text.lower()
    taken: list[tuple[int, int]] = []
    found: list[tuple[int, str]] = []
    for phrase in sorted(HYPE_PHRASES, key=len, reverse=True):
        start = 0
        while (i := lower.find(phrase, start)) >= 0:
            end = i + len(phrase)
            start = end
            # Latin phrases must stand as whole words
            before = lower[i - 1] if i > 0 else ""
            after = lower[end] if end < len(lower) else ""
            if _LATIN_START.match(phrase) and (_LATIN.match(before) or _LATIN.match(after)):
                continue
            if any(i < e and end > s for s, e in taken):
                continue
            taken.append((i, end))
            if not any(f.lower() == phrase for _, f in found):
                found.append((i, text[i:end]))
    return [phrase for _, phrase in sorted(found, key=lambda f: f[0])]


_SYMBOL_GOLD_RE = re.compile(
    rf"xau\s*/?\s*usd|(?<!{_AW})gold(?!{_AW})|(?<!{_L})(?:ال)?ذهب(?!{_L})|(?<!{_L})(?:ال)?دهب(?!{_L})",
    re.IGNORECASE,
)
_SYMBOL_PAIR_RE = re.compile(rf"(?<!{_AW})([A-Z]{{3}})\s*/?\s*([A-Z]{{3}})(?!{_AW})")


def _symbol_in(text: str) -> str | None:
    if _SYMBOL_GOLD_RE.search(text):
        return "XAUUSD"
    m = _SYMBOL_PAIR_RE.search(text.upper())
    return f"{m.group(1)}{m.group(2)}" if m else None


# --- extraction ----------------------------------------------------------------------------------

_ZONE_SEPARATOR_RE = re.compile(r"\s*(?:-|–|—|/|~|to|الى|إلى)\s*", re.IGNORECASE)


@dataclass(frozen=True)
class _Mark:
    kind: str
    start: int
    end: int


def extract(raw: str) -> Extraction:
    """Deterministic rule-based extraction. Conservative: a field is filled only when the
    message states it next to its keyword; nothing is inferred."""
    text = normalise_text(raw)
    marks = []
    for m in _KEYWORD_RE.finditer(text):
        group = next((i for i, g in enumerate(m.groups()) if g is not None), 2)
        marks.append(_Mark(_KEYWORDS[group][0], m.start(), m.end()))
    nums = _numbers(text)
    # small numbers next to large prices are counts or distances ("+18", "2 targets")
    ordered = sorted(n.value for n in nums)
    median = ordered[len(ordered) // 2] if ordered else 0
    prices = [n for n in nums if n.value >= median * 0.5]

    first = next((m for m in marks if m.kind in ("BUY", "SELL")), None)
    direction: Direction = first.kind if first else "UNKNOWN"  # type: ignore[assignment]

    def segment(i: int) -> list[_Num]:
        start = marks[i].end
        end = marks[i + 1].start if i + 1 < len(marks) else len(text)
        return [n for n in prices if n.index >= start and n.end <= end]

    entry: float | None = None
    zone: tuple[float, float] | None = None
    stop: float | None = None
    targets: list[float] = []

    def set_entry(found: list[_Num]) -> None:
        nonlocal entry, zone
        if entry is not None or zone is not None or not found:
            return
        a = found[0]
        b = found[1] if len(found) > 1 else None
        if b is not None and _ZONE_SEPARATOR_RE.fullmatch(text[a.end : b.index]):
            zone = (min(a.value, b.value), max(a.value, b.value))
        else:
            entry = a.value

    for i, mark in enumerate(marks):
        found = segment(i)
        if mark.kind == "SL":
            if stop is None and found:
                stop = found[0].value
        elif mark.kind == "TP":
            for n in found:
                if n.value not in targets:
                    targets.append(n.value)
        else:
            set_entry(found)
    # "XAUUSD 4120 BUY": a price before every keyword is the entry
    if entry is None and zone is None and marks:
        set_entry([n for n in prices if n.end <= marks[0].start])

    hype = _hype_in(text)
    has_levels = entry is not None or zone is not None or stop is not None or bool(targets)
    return Extraction(
        symbol=_symbol_in(text),
        direction=direction,
        entry_price=entry,
        entry_zone=zone,
        stop_loss=stop,
        take_profits=targets,
        has_open_or_trailing_sl=bool(_OPEN_SL_RE.search(text)),
        hype_phrases=hype,
        is_pure_advertisement=not has_levels and (bool(hype) or bool(_AD_MARKERS_RE.search(text))),
    )


def _num(value: float) -> str:
    """A price as JavaScript's ``String(number)`` writes it (4095, 4123.5)."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def grounding_errors(e: Extraction, message: str) -> list[str]:
    """Values of an extraction that the message does not contain (prices and hype phrases)."""
    written = set(prices_in_text(message))
    prices = [e.entry_price, *(e.entry_zone or ()), e.stop_loss, *e.take_profits]
    text = normalise_text(message).lower()
    return [
        *(_num(p) for p in prices if p is not None and p not in written),
        *(f'"{h}"' for h in e.hype_phrases if normalise_text(h).lower() not in text),
    ]


# --- audit ---------------------------------------------------------------------------------------


def _round(value: float, digits: int) -> float:
    """JavaScript's ``Math.round(v * 10**d) / 10**d`` (half up, not Python's half even)."""
    scale = 10**digits
    return math.floor(value * scale + 0.5) / scale


def _points(a: float, b: float) -> float:
    return _round(abs(a - b) * POINTS_PER_USD, 1)


def _price(value: float) -> str:
    return f"{value:,.2f}"


def _pts(value: float) -> str:
    text = f"{value:,.1f}"
    return text[:-2] if text.endswith(".0") else text


def format_risk_reward(ratio: float | None) -> str | None:
    return f"1 : {ratio:.2f}" if ratio is not None and math.isfinite(ratio) else None


def _strip_period(text: str) -> str:
    return text[:-1] if text.endswith(".") else text


def audit(extraction: Extraction, live_market_price: float | None) -> Audit:
    """Audits an extracted signal against the live XAU/USD price. Same input, same output."""
    e = replace(extraction, symbol=normalize_symbol(extraction.symbol))
    live = (
        live_market_price
        if live_market_price is not None
        and math.isfinite(live_market_price)
        and live_market_price > 0
        else None
    )
    entry_reference: float | None
    entry_source: EntrySource | None
    if e.entry_price is not None:
        entry_reference, entry_source = e.entry_price, "entry"
    elif e.entry_zone:
        entry_reference, entry_source = _round((e.entry_zone[0] + e.entry_zone[1]) / 2, 2), "zone"
    elif live is not None and not e.is_pure_advertisement:
        entry_reference, entry_source = live, "live"
    else:
        entry_reference, entry_source = None, None

    tp1 = e.take_profits[0] if e.take_profits else None
    sl_points = (
        _points(entry_reference, e.stop_loss)
        if entry_reference is not None and e.stop_loss is not None
        else None
    )
    tp1_points = (
        _points(entry_reference, tp1) if entry_reference is not None and tp1 is not None else None
    )

    inverted = False
    if entry_reference is not None and e.direction != "UNKNOWN":
        buy = e.direction == "BUY"
        bad_stop = e.stop_loss is not None and (
            e.stop_loss >= entry_reference if buy else e.stop_loss <= entry_reference
        )
        bad_target = any(
            (tp <= entry_reference if buy else tp >= entry_reference) for tp in e.take_profits
        )
        inverted = bad_stop or bad_target

    ratio = (
        _round(tp1_points / sl_points, 2)
        if not inverted and sl_points is not None and sl_points > 0 and tp1_points is not None
        else None
    )
    ratio_text = format_risk_reward(ratio)
    deviation = (
        _round(entry_reference - live, 2)
        if live is not None and entry_reference is not None and entry_source != "live"
        else None
    )
    deviation_points = _round(abs(deviation) * POINTS_PER_USD, 1) if deviation is not None else None

    flags: list[Flag] = []

    def add(code: str, severity: Severity, penalty: int, title: tuple[str, str], en: str, ar: str):
        flags.append(Flag(code, severity, penalty, {"en": title[0], "ar": title[1]}, en, ar))

    if e.is_pure_advertisement:
        add(
            "PURE_ADVERTISEMENT",
            "critical",
            RULES.pure_advertisement,
            ("Pure Promotional Advertisement", "إعلان ترويجي بحت"),
            "The message is a promotional advertisement with no actionable entry, stop loss, or "
            "target to audit.",
            "الرسالة إعلان ترويجي بحت ولا تحتوي على سعر دخول أو وقف خسارة أو هدف يمكن تدقيقه.",
        )

    if e.stop_loss is None or e.has_open_or_trailing_sl:
        if e.has_open_or_trailing_sl and e.stop_loss is None:
            detail_en = (
                "No fixed stop loss price is given (marked open or trailing), exposing the "
                "account to unlimited risk."
            )
            detail_ar = (
                "لا يوجد سعر ثابت لوقف الخسارة (مفتوح أو متحرك)، ما يعرّض الحساب لمخاطرة غير محدودة."
            )
        elif e.has_open_or_trailing_sl:
            detail_en = "Stop loss is marked open or trailing rather than a fixed protective price."
            detail_ar = "وقف الخسارة موصوف بأنه مفتوح أو متحرك وليس سعراً ثابتاً للحماية."
        else:
            detail_en = "No stop loss price is given, exposing the account to unlimited risk."
            detail_ar = "لا يوجد سعر لوقف الخسارة، ما يعرّض الحساب لمخاطرة غير محدودة."
        add(
            "MISSING_STOP_LOSS",
            "critical",
            RULES.missing_stop_loss,
            (
                "No Stop Loss — Unlimited Account Risk",
                "لا يوجد وقف خسارة — مخاطرة غير محدودة على الحساب",
            ),
            detail_en,
            detail_ar,
        )

    if inverted and entry_reference is not None:
        buy = e.direction == "BUY"
        side_en = (
            "a BUY requires SL below entry and TP above entry"
            if buy
            else "a SELL requires SL above entry and TP below entry"
        )
        side_ar = (
            "صفقة الشراء تتطلب وقفاً أدنى من الدخول وهدفاً أعلاه"
            if buy
            else "صفقة البيع تتطلب وقفاً أعلى من الدخول وهدفاً أدناه"
        )
        add(
            "INVERTED_LEVELS",
            "critical",
            RULES.inverted_levels,
            ("Inverted Levels — Logically Invalid Setup", "مستويات معكوسة — إعداد غير منطقي"),
            f"The levels contradict the {e.direction} direction: {side_en} "
            f"(entry {_price(entry_reference)}).",
            f"المستويات تناقض اتجاه {'الشراء' if buy else 'البيع'}: {side_ar} "
            f"(الدخول {_price(entry_reference)}).",
        )

    if (
        ratio is not None
        and ratio < RULES.rr_trap_below
        and sl_points is not None
        and tp1_points is not None
        and ratio_text is not None
    ):
        add(
            "RR_TRAP",
            "high",
            RULES.rr_trap,
            ("Poor Risk-to-Reward Trap", "فخ نسبة عائد إلى مخاطرة ضعيفة"),
            f"The trade risks {_pts(sl_points)} points to make {_pts(tp1_points)} points "
            f"(risk-to-reward {ratio_text}, below 1 : 1.00).",
            f"الصفقة تخاطر بـ {_pts(sl_points)} نقطة مقابل ربح {_pts(tp1_points)} نقطة "
            f"(نسبة المخاطرة إلى العائد {ratio_text}، أقل من 1 : 1.00).",
        )

    if sl_points is not None and sl_points > RULES.wide_stop_loss_above_points:
        limit = RULES.wide_stop_loss_above_points
        add(
            "WIDE_STOP_LOSS",
            "warning",
            RULES.wide_stop_loss,
            (
                "Excessively Wide Stop Loss Designed to Pad Win Rate",
                "وقف خسارة واسع جداً لتضخيم نسبة النجاح",
            ),
            f"The stop loss is {_pts(sl_points)} points ({_price(sl_points * POINT_USD)} USD) "
            f"away, wider than {limit} points.",
            f"وقف الخسارة يبعد {_pts(sl_points)} نقطة ({_price(sl_points * POINT_USD)} دولار)، "
            f"وهو أوسع من {limit} نقطة.",
        )

    if (
        deviation is not None
        and deviation_points is not None
        and live is not None
        and abs(deviation) > RULES.stale_entry_above_usd
    ):
        usd, pts = RULES.stale_entry_above_usd, _pts(RULES.stale_entry_above_points)
        add(
            "STALE_ENTRY",
            "warning",
            RULES.stale_entry,
            (
                "Entry Price Far From Live XAU/USD Market",
                "سعر الدخول بعيد جداً عن سعر XAU/USD الحالي",
            ),
            f"The entry is {_price(abs(deviation))} USD ({_pts(deviation_points)} points) "
            f"{'above' if deviation > 0 else 'below'} live XAU/USD {_price(live)}, exceeding "
            f"{usd}.00 USD ({pts} points).",
            f"سعر الدخول {'أعلى' if deviation > 0 else 'أدنى'} من السعر الحالي {_price(live)} "
            f"بمقدار {_price(abs(deviation))} دولار ({_pts(deviation_points)} نقطة)، متجاوزاً حد "
            f"{usd}.00 دولاراً ({pts} نقطة).",
        )

    used = 0
    for phrase in e.hype_phrases:
        penalty = min(RULES.hype_phrase, max(0, RULES.hype_phrase_max - used))
        used += penalty
        if penalty > 0:
            en = f'Hype or scam wording detected: "{phrase}".'
            ar = f'عبارة مبالغة أو احتيال: "{phrase}".'
        else:
            cap = RULES.hype_phrase_max
            en = (
                f"Additional hype wording detected (hype penalty cap of -{cap} reached): "
                f'"{phrase}".'
            )
            ar = (
                f'عبارة مبالغة إضافية (تم بلوغ الحد الأقصى لخصم عبارات المبالغة {cap}): "{phrase}".'
            )
        add(
            "HYPE_PHRASE",
            "warning",
            penalty,
            ("Promotional Hype / Scam Language", "لغة مبالغة أو احتيال ترويجي"),
            en,
            ar,
        )

    if e.direction == "UNKNOWN" and not e.is_pure_advertisement:
        add(
            "NO_DIRECTION",
            "info",
            0,
            ("No Trade Direction", "لا يوجد اتجاه للصفقة"),
            "The message does not state BUY or SELL.",
            "الرسالة لا تحدد الشراء أو البيع.",
        )
    if not e.take_profits and not e.is_pure_advertisement:
        add(
            "NO_TAKE_PROFIT",
            "info",
            0,
            ("No Take Profit Level", "لا يوجد هدف لجني الأرباح"),
            "No take-profit price is specified.",
            "لا يوجد سعر محدد لجني الأرباح.",
        )
    if entry_source == "live" and live is not None:
        add(
            "ENTRY_FROM_LIVE_PRICE",
            "info",
            0,
            ("Measured From Live Market Price", "قِيست المسافات من السعر الحالي"),
            "No entry price is given, so distances are measured from the live XAU/USD price of "
            f"{_price(live)}.",
            f"لا يوجد سعر دخول محدد، لذلك قيست المسافات من السعر الحالي {_price(live)}.",
        )

    score = max(0, min(100, 100 - sum(f.penalty for f in flags)))
    verdict: Verdict = (
        "PROFESSIONAL_SETUP"
        if score >= RULES.professional_from
        else "HIGH_RISK_CAUTION"
        if score >= RULES.high_risk_from
        else "LIKELY_BS_TRAP"
    )
    metrics = Metrics(
        entry_reference=entry_reference,
        entry_source=entry_source,
        sl_points=sl_points,
        tp1_points=tp1_points,
        risk_reward_ratio=ratio,
        risk_reward_formatted=ratio_text,
        live_price=live,
        live_price_deviation=deviation,
        live_price_deviation_points=deviation_points,
    )
    return Audit(e, metrics, flags, score, verdict, _explain(verdict, score, metrics, flags))


VERDICT_TEXT: dict[str, dict[str, str]] = {
    "PROFESSIONAL_SETUP": {"en": "Professional setup", "ar": "إعداد احترافي"},
    "HIGH_RISK_CAUTION": {"en": "High risk, use caution", "ar": "مخاطرة عالية، توخَّ الحذر"},
    "LIKELY_BS_TRAP": {"en": "Likely a misleading trap", "ar": "على الأرجح فخ مضلل"},
}

DISCLAIMER = "Educational risk analysis only, not financial advice."


def _explain(verdict: Verdict, score: int, m: Metrics, flags: list[Flag]) -> dict[str, str]:
    """Built only from the computed numbers and flags: it never makes a claim of its own."""
    en = [f"{VERDICT_TEXT[verdict]['en']}: credibility score {score} out of 100."]
    ar = [f"{VERDICT_TEXT[verdict]['ar']}: درجة المصداقية {score} من 100."]
    if m.sl_points is not None and m.tp1_points is not None:
        rr_en = f", risk-to-reward {m.risk_reward_formatted}" if m.risk_reward_formatted else ""
        rr_ar = (
            f"، ونسبة المخاطرة إلى العائد {m.risk_reward_formatted}"
            if m.risk_reward_formatted
            else ""
        )
        sl, tp1 = _pts(m.sl_points), _pts(m.tp1_points)
        en.append(f"Stop loss {sl} points, first target {tp1} points{rr_en}.")
        ar.append(
            f"وقف الخسارة {_pts(m.sl_points)} نقطة، والهدف الأول {_pts(m.tp1_points)} نقطة{rr_ar}."
        )
    penalised = [f for f in flags if f.penalty > 0]
    if penalised:
        en.append(
            "Deductions: "
            + "; ".join(f"{_strip_period(f.en)} (-{f.penalty})" for f in penalised)
            + "."
        )
        ar.append(
            "الخصومات: "
            + "؛ ".join(f"{_strip_period(f.ar)} (خصم {f.penalty})" for f in penalised)
            + "."
        )
    else:
        en.append(
            "No rule was violated: stop loss is defined, levels match the direction, reward "
            "exceeds risk, and entry is near the live market."
        )
        ar.append(
            "لم تُخرق أي قاعدة: وقف الخسارة محدد، والمستويات تتفق مع الاتجاه، والعائد أكبر من "
            "المخاطرة، والدخول قريب من السعر الحالي."
        )
    en.append(DISCLAIMER)
    ar.append("هذا تحليل تعليمي للمخاطر فقط وليس نصيحة مالية.")
    return {"en": " ".join(en), "ar": " ".join(ar)}
