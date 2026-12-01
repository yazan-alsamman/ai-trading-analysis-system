"""Local validation-only zero-shot inference using the research Ollama endpoint."""

import hashlib
import html
import json
import re
import sqlite3
import time

import httpx

from app.research.sentiment.baselines import GEMINI_PROMPT, LABELS, SEED, evaluate
from app.research.sentiment.qwen import INVALID

MODEL = "qwen3.5:4b-q4_K_M"
DIGEST = "d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04"
OPTIONS = {"temperature": 0, "seed": SEED, "num_predict": 12, "num_ctx": 1024}
DIRECTION_PROMPT = (
    "Classify the price direction of gold described in this headline. "
    "Use positive for a rise, gain or upward move in gold; negative for a fall, loss "
    "or downward move; neutral for unchanged, flat, range-bound or no clear direction. "
    "Focus on gold itself, not another asset or the emotional tone. "
    "Reply with exactly one word: positive, negative, or neutral. Headline: {headline}"
)


def score(cfg, validation, prompt=GEMINI_PROMPT):
    with httpx.Client(base_url="http://127.0.0.1:11436", trust_env=False, timeout=300) as client:
        tags = client.get("/api/tags").raise_for_status().json()["models"]
        if not any(m["name"] == MODEL and m["digest"] == DIGEST for m in tags):
            raise RuntimeError("Expected pinned Qwen model at research endpoint")
        info = client.post("/api/show", json={"model": MODEL}).raise_for_status().json()
        meta = {
            "model": MODEL,
            "manifest_digest": DIGEST,
            "runtime": client.get("/api/version").raise_for_status().json()["version"],
            "quantization": info["details"]["quantization_level"],
            "model_blobs": re.findall(r"^FROM .*/sha256-([a-f0-9]{64})$", info["modelfile"], re.M),
            "prompt": prompt,
            "options": OPTIONS,
            "think": False,
        }
        signature = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
        conn = sqlite3.connect(cfg.root / "qwen-validation.sqlite")
        predicted = []
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS answers (k TEXT PRIMARY KEY, answer TEXT)")
            for index, headline in enumerate(validation["headline"], 1):
                key = hashlib.sha256((signature + headline).encode()).hexdigest()
                cached = conn.execute("SELECT answer FROM answers WHERE k=?", (key,)).fetchone()
                if cached is None:
                    payload = {
                        "model": MODEL,
                        "stream": False,
                        "think": False,
                        "messages": [{"role": "user", "content": prompt.format(headline=headline)}],
                        "options": OPTIONS,
                        "keep_alive": "30m",
                    }
                    for attempt in range(3):
                        try:
                            response = (
                                client.post("/api/chat", json=payload).raise_for_status().json()
                            )
                            break
                        except httpx.TransportError:
                            if attempt == 2:
                                raise
                            time.sleep(2)
                    answer = response["message"]["content"].strip().lower()
                    if response["message"].get("thinking") or answer not in LABELS:
                        answer = INVALID
                    with conn:
                        conn.execute("INSERT OR IGNORE INTO answers VALUES (?,?)", (key, answer))
                else:
                    answer = cached[0]
                predicted.append(answer)
                if index % 250 == 0:
                    print(f"{index}/{len(validation)}", flush=True)
        finally:
            conn.close()
    scores = evaluate(validation["label"], predicted)
    return {**scores, "invalid_responses": predicted.count(INVALID), "run": meta}, predicted


# Row identifiers from the chronological training partition.
TRAIN_EXAMPLE_IDS = (4358, 167, 7848, 8167, 4398, 8558)


BALANCED_EXAMPLE_IDS = (4358, 167, 8167, 7848, 9696, 8558, 801, 6768, 4398)


def train_example_prompt(train, *, balanced=False):
    ids = BALANCED_EXAMPLE_IDS if balanced else TRAIN_EXAMPLE_IDS
    examples = train.set_index("row_id").loc[list(ids)]
    if balanced and examples.label.value_counts().to_dict() != dict.fromkeys(LABELS, 3):
        raise ValueError("Expected three training examples for each label")
    lines = [
        "Classify the reported direction of the gold price. A reported gain or new high is "
        "positive; a reported decline or new low is negative. Use neutral for a steady price "
        "or when no move in gold itself is reported. Distinguish trade calls, forecasts, "
        "import duties, volumes and company news from an actual price move. When another "
        "asset moves, identify what gold did. Reply with one word: positive, negative or neutral.",
        "Labeled examples:",
    ]
    if balanced:
        lines.insert(
            1,
            "Read the whole headline for a price move even in a secondary clause. "
            "Holding higher or retaining part of a gain is positive; holding lower or "
            "retaining part of a loss is negative. A new low or a retreat below a level "
            "indicates a fall. Simply staying near a level is neutral. A forecast or "
            "trade call alone does not establish a realized move.",
        )
    for row in examples.itertuples():
        # Protect literal braces in training text when interpolating the final headline.
        headline = row.headline.replace("{", "{{").replace("}", "}}")
        lines.append(f"{headline} => {row.label}")
    return "\n".join([*lines, "Headline: {headline}", "Label:"])


REVIEW_EXAMPLE_IDS = (393, 1084, 6139, 9696, 2718, 1354)


def neutral_review_prompt(train):
    examples = train.set_index("row_id").loc[list(REVIEW_EXAMPLE_IDS)]
    if examples.label.value_counts().to_dict() != dict.fromkeys(LABELS, 2):
        raise ValueError("Expected two review examples for each label")
    lines = [
        "Read this financial headline. How is gold trading? Answer positive for upward, "
        "negative for downward, neutral for flat or unspecified. Financial headlines often "
        "omit verbs: relative price language can state the move. Use all clauses. "
        "A level alone, a trade instruction alone or a change in a non-price quantity "
        "does not specify a move. Answer one word.",
    ]
    for row in examples.itertuples():
        headline = row.headline.replace("{", "{{").replace("}", "}}")
        lines.append(f"{headline} => {row.label}")
    return "\n".join([*lines, "Headline: {headline}", "Label:"])


# A conservative routing rule for the balanced baseline's neutral predictions.
# Match reported price action in the same clause as the gold instrument.
_GOLD = r"(?:spot\s+gold|gold|bullion|yellow\s+metal)(?:\s+(?:prices?|futures?|rates?))?"
_MOVE = (
    r"(?:ris(?:e[sn]?|ing)|rose|climb(?:s|ed|ing)?|gain(?:s|ed|ing)?|rall(?:y|ies|ied|ying)|"
    r"jump(?:s|ed|ing)?|rebound(?:s|ed|ing)?|surge[sd]?|advanc(?:e[sd]?|ing)|"
    r"fall(?:s|en|ing)?|fell|drop(?:s|ped|ping)?|declin(?:e[sd]?|ing)|"
    r"slip(?:s|ped|ping)?|slid(?:e[sd]?|ing)?|los(?:e[st]?|ing)|lost|"
    r"retreat(?:s|ed|ing)?|dip(?:s|ped|ping)?|tumbl(?:e[sd]?|ing)|plung(?:e[sd]?|ing)|"
    r"eas(?:e[sd]?|ing)|weaken(?:s|ed|ing)?|recover(?:s|ed|ing)?)"
)
_RELATIVE = (
    r"(?:(?:trad(?:e[sd]?|ing)|settl(?:e[sd]?|ing)|clos(?:e[sd]?|ing)|"
    r"end(?:s|ed)?|hold(?:s|ing)?|held|open(?:s|ed)?|edge[sd]?|inch(?:es|ed)?)\s+)?"
    r"(?:(?:the\s+)?(?:week|session|day)\s+)?(?:slightly\s+|modestly\s+|steady\s+to\s+)?(?:higher|lower|weaker|stronger)|"
    r"(?:par(?:e[sd]?|ing)|trim(?:s|med)?|cuts?|holds?|held|extend(?:s|ed)?|erase[sd]?)\s+"
    r"(?:(?:some|early|earlier|its|session)\s+)*(?:gains?|loss(?:es)?)|"
    r"(?:clos(?:e[sd]?)|settl(?:e[sd]?)|move[sd]?|drops?|dropped|climbs?|climbed)\s+back\s+(?:above|below|under)|"
    r"(?:open[s]?|opened|ends?|ended)\s+(?:the\s+)?(?:week|day|session)\s+(?:up|down)|"
    r"(?:up|down)\s+(?:[$£€]\s*)?\d+(?:\.\d+)?%?|"
    r"(?:hits?|hit|reaches?|reached|sets?|set)\s+(?:a\s+)?(?:new|record|all-time)\s+(?:high|low)"
)
_PRICE_ACTION = re.compile(
    rf"\b{_GOLD}\s+(?:(?:is|are|has|have|was|were|again|sharply|slightly)\s+)*"
    rf"(?:{_MOVE}\b|(?:{_RELATIVE})(?!\w))|"
    r"\b(?:rising|falling|higher|lower|soaring|declining)\s+gold\s+(?:prices?|rates?)\b|"
    r"\bgold\s+price\s+(?:drop|decline|increase|rise|plunge|surge)\b",
    re.I,
)
_UNREALIZED = re.compile(
    r"\b(?:if|unless|should|would|could|might|may|will|likely|expect\w*|forecast\w*|"
    r"predict\w*|project\w*|outlook|target\w*|advis\w*|recommend\w*|poised|set to|"
    r"potential|hopes? (?:to|for)|(?:buy|sell|short) (?:into |spot |comex |mcx )?gold)\b",
    re.I,
)


_OTHER_SUBJECT = re.compile(
    r"\b(?:demand|sales?|imports?|exports?|dut(?:y|ies)|tariffs?|tax(?:es)?|holdings?|"
    r"bets?|interest|positions?|investments?|volume|premium|discount|appetite)\s+"
    r"(?:(?:in|on|for|of)\s+)?(?:physical\s+)?$|"
    r"\b(?:royal|barrick|yamana|kinross|eldorado|newcrest|black)\s+$",
    re.I,
)


def reported_gold_move(headline: str) -> bool:
    """Flag explicit bullion price action for review using headline text alone."""
    for clause in re.split(r"[;!?]|\s+[|–—]\s+", html.unescape(headline)):
        if _UNREALIZED.search(clause) or "?" in headline:
            continue
        for match in _PRICE_ACTION.finditer(clause):
            if not _OTHER_SUBJECT.search(clause[: match.start()]):
                return True
    return False


# Train examples for the extension and counterexamples, reported in the notebook.
EXTENSION_TRAIN_IDS = (3326, 4606, 1084, 4894, 1131, 5354, 9080, 549, 2343, 1868)
_MARKET_LEVEL = re.compile(
    rf"\b{_GOLD}\s+(?:(?:settles?|settled|closes?|closed)\s+)?(?:above|below|under)\s+"
    r"(?:\$|usd\s*|rs\.?\s*)[\d,.]+(?:/oz)?\s+"
    r"(?:on|as|after|amid|at (?:the )?(?:lowest|highest))\b",
    re.I,
)
_MARKET_TONE = re.compile(
    rf"\b{_GOLD}\s+(?:(?:up|down)\s+(?:on|as|after|amid)|"
    r"(?:holds?|held|trades?)\s+firm\b[^;]{0,85}\b(?:gains?|rally)|"
    r"(?:loses?|lost)\s+(?:its\s+)?(?:glitter|lustre|luster))\b|"
    rf"\b(?:takes?|took)\s+(?:the\s+)?(?:glitter|lustre|luster)\s+off\s+{_GOLD}\b|"
    rf"\b(?:supports?|lifts?|boosts?|buoys?)\s+{_GOLD}\s*(?:$|[,;])",
    re.I,
)


def extended_gold_move(headline: str) -> bool:
    if reported_gold_move(headline):
        return True
    text = html.unescape(headline)
    if "?" in text:
        return False
    # Independent market clauses can report a move alongside a forecast.
    clauses = re.split(r";|,\s*(?=(?:but\b|gold\b|bullion\b|yellow metal\b))", text, flags=re.I)
    for clause in [text, *clauses]:
        if _UNREALIZED.search(clause):
            continue
        for pattern in (_MARKET_LEVEL, _MARKET_TONE):
            for match in pattern.finditer(clause):
                if not _OTHER_SUBJECT.search(clause[: match.start()]):
                    return True
    return False


# Price language for which a neutral or opposite-direction answer merits a second look.
_PRICE_DETAIL = re.compile(
    rf"\b{_GOLD}\s+(?:(?:par(?:e[sd]?|ing)|cuts?|trim(?:s|med)?)\s+"
    r"(?:(?:its|some|earlier|early)\s+)*(?:gains?|loss(?:es)?)|"
    r"open(?:s|ed)?\s+(?:(?:the\s+)?(?:week|day|session)\s+)?(?:up|down|higher|lower)|"
    r"hold[s]?\s+firm\b[^;]{0,85}\bcaps?\s+(?:the\s+)?gains?)\b|"
    r"\b(?:falling|rising)\s+gold prices?\b|\bgold price (?:drop|rise|decline|increase)\b",
    re.I,
)
_LEVEL_CONSEQUENCE = re.compile(
    rf"^(?:spot\s+|comex\s+|mcx\s+)?{_GOLD}\s+(?:above|below|under)\s+"
    r"(?:\$|usd\s*|rs\.?\s*)[\d,.]+(?:/oz)?\s+(?:may|could)\s+\w+",
    re.I,
)
DETAIL_TRAIN_IDS = (74, 1787, 801, 3485, 4986, 4606, 1084)


def price_detail_candidate(headline: str) -> bool:
    text = html.unescape(headline).strip()
    if "?" in text:
        return False
    if _LEVEL_CONSEQUENCE.search(text):
        return True
    for clause in text.split(";"):
        if _UNREALIZED.search(clause):
            continue
        for match in _PRICE_DETAIL.finditer(clause):
            if not _OTHER_SUBJECT.search(clause[: match.start()]):
                return True
    return False


def price_detail_prompt(train):
    examples = train.set_index("row_id").loc[list(DETAIL_TRAIN_IDS)]
    lines = [
        "Label the reported gold price direction in this headline: positive, negative or neutral. "
        "Read an opening up or down as a price change. A smaller remaining gain is still a gain; "
        "a smaller remaining loss is still a loss. If a later clause limits gains, check whether "
        "a gain remains. A buyer reaction to a stated price fall does not cancel the fall. "
        "Distinguish a reported level with a directional comparison from a conditional trade "
        "instruction. Use neutral if no direction can be established. Reply with one label."
    ]
    for row in examples.itertuples():
        headline = row.headline.replace("{", "{{").replace("}", "}}")
        lines.append(f"{headline} => {row.label}")
    return "\n".join([*lines, "Headline: {headline}", "Label:"])


def needs_price_detail_review(headline: str, prior: str) -> bool:
    if not price_detail_candidate(headline):
        return False
    if prior == "neutral":
        return True
    # Revisit a directional call only when its sign conflicts with the retained gain/loss.
    match = re.search(
        rf"\b{_GOLD}\s+(?:par(?:e[sd]?|ing)|cuts?|trim(?:s|med)?)\s+"
        r"(?:(?:its|some|earlier|early)\s+)*(gains?|loss(?:es)?)\b",
        headline,
        re.I,
    )
    return bool(
        match and prior == ("negative" if match[1].lower().startswith("gain") else "positive")
    )


OUTLOOK_TRAIN_IDS = (2012, 4474, 1942, 4761, 4183, 3125, 1868, 1084)
_OUTLOOK_MOVE = (
    r"(?:rise|fall|slip|drop|climb|decline|dip|rally|"
    r"(?:trade|move|correct)\s+(?:higher|lower))"
)
_GOLD_OUTLOOK = re.compile(
    rf"\b{_GOLD}\s+(?:may|could|is expected to|is likely to)\s+{_OUTLOOK_MOVE}\b|"
    rf"\bexpect(?:s|ed)?\s+{_GOLD}\s+to\s+{_OUTLOOK_MOVE}\b",
    re.I,
)
_OUTLOOK_CONTEXT = re.compile(
    r"^\s+(?:to\s+(?:rs\.?\s*|usd\s*|\$)\d|on\s+\w|today\b|this\s+(?:week|month)\b)",
    re.I,
)


def explicit_gold_outlook(headline: str) -> bool:
    text = html.unescape(headline)
    if "?" in text or re.search(r"\b(?:if|unless|buy|sell|short|not|unlikely)\b", text, re.I):
        return False
    return any(
        not _OTHER_SUBJECT.search(text[: m.start()]) and _OUTLOOK_CONTEXT.match(text[m.end() :])
        for m in _GOLD_OUTLOOK.finditer(text)
    )


def outlook_prompt(train):
    lines = [
        "Classify the direction expressed about the gold price, including an explicit forecast. "
        "A stated rise or higher trading is positive; a stated fall or lower trading is negative. "
        "A numeric target or test of a level alone gives no direction. Distinguish gold price "
        "from demand, imports, mining shares and trading instructions. Reply with one label."
    ]
    for row in train.set_index("row_id").loc[list(OUTLOOK_TRAIN_IDS)].itertuples():
        headline = row.headline.replace("{", "{{").replace("}", "}}")
        lines.append(f"{headline} => {row.label}")
    return "\n".join([*lines, "Headline: {headline}", "Label:"])


SECTOR_TRAIN_IDS = (433, 1868, 8755, 1527, 466, 6102, 1444, 8637, 4761, 3125)
_SECTOR_TOPIC = re.compile(
    r"\bgold\s+(?:demand|imports?|importers?|exports?|buying|buyers?|rush|miners?|stocks|shares)\b|"
    r"\b(?:demand|imports?|exports?)\s+(?:for|of)\s+gold\b|"
    r"\bdemand\s+(?:slump|surge|drop)\b.{0,85}\bgold\b",
    re.I,
)
_REVERSE_OUTLOOK = re.compile(
    r"\b(?:expect(?:s|ed)?|forecast(?:s)?)\s+(?:a\s+)?(?:higher|lower|"
    r"(?:bounce\s*back|rebound|rally|decline|drop)\s+in)\s+(?:gold|bullion)\b|"
    r"\b(?:bullish|bearish)\s+trend\s+(?:may|could|will)\s+continue\s+in\s+(?:gold|bullion)\b|"
    r"\b(?:gold|bullion)\b[^;]{0,70}\bfurther\s+(?:losses|gains)\s+seen\s+ahead\b",
    re.I,
)


def sector_review_reason(headline: str) -> str:
    text = html.unescape(headline)
    if "?" not in text and not re.search(r"\b(?:not|unless|if)\b", text, re.I):
        if _REVERSE_OUTLOOK.search(text):
            return "explicit bullion outlook"
    if _SECTOR_TOPIC.search(text):
        return "demand, flows or mining"
    return ""


def sector_prompt(train):
    lines = [
        "Classify a gold-market headline as positive, negative or neutral using the labeled "
        "examples. Read which quantity moved. Demand and imports measured in tonnes or money, "
        "changes in import policy and company news alone need not indicate a bullion price move. "
        "Look for an explicit price direction, a forecast of that direction, or clearly "
        "directional gold-market framing. A price target alone has no direction. "
        "Return exactly one label."
    ]
    for row in train.set_index("row_id").loc[list(SECTOR_TRAIN_IDS)].itertuples():
        headline = row.headline.replace("{", "{{").replace("}", "}}")
        lines.append(f"{headline} => {row.label}")
    return "\n".join([*lines, "Headline: {headline}", "Label:"])


# Pairs of separately stated market signals. An amount or percentage is not a second signal.
PAIR_TRAIN_IDS = (8755, 1868, 1527, 1576, 466, 6102, 429, 4977)
_PHYSICAL_SUBJECT = r"(?:demand|imports?|exports?)"
_PARTICIPANT = r"(?:buyers?|buying|purchases?|consumers?|jewellers?|orders?)"
_MINERS = r"(?:gold[- ]mining stocks|gold (?:miners|stocks|shares))"
_BENCHMARK = r"(?<!gold )(?<!mining )(?:shares|stocks|equities|market|benchmark|index)"
_UP = (
    r"(?:ris(?:e|es|ing)|rose|rall(?:y|ies|ied)|surge[sd]?|jump(?:s|ed)?"
    r"|gain(?:s|ed)?|higher|up|pick(?:s|ed)? up|accelerat(?:e|es|ed))"
)
_DOWN = (
    r"(?:fall(?:s|ing)?|fell|slump(?:s|ed)?|declin(?:e|es|ed)|drop(?:s|ped)?"
    r"|weaken(?:s|ed)?|slide[sd]?|lower|down|slow(?:s|ed|down)?|cool(?:s|ed)?)"
)


def _signal_clauses(text: str, subject: str, movement: str) -> list[tuple[int, int]]:
    # Adjacent subject and move, with short financial modifiers ("edge higher", "go slow").
    link = r"(?:\s+(?:set\s+to|to|go|edge[sd]?|sharply|slightly|broadly|turns?)){0,2}\s+"
    return [m.span() for m in re.finditer(rf"\b{subject}{link}{movement}\b", text, re.I)]


def paired_sector_evidence(headline: str) -> tuple[str, str]:
    text = html.unescape(headline)
    if re.search(
        r"\?|\b(?:not|no|never|if|unless|unlike|duty|tariff|smuggling|curbs?)\b", text, re.I
    ):
        return "", ""
    signals = []
    for direction, move in (("positive", _UP), ("negative", _DOWN)):
        for first, second, reason in (
            (_PHYSICAL_SUBJECT, _PARTICIPANT, "flow and buyer activity"),
            (r"(?:imports?|exports?)", r"demand", "trade flow and demand"),
            (_MINERS, _BENCHMARK, "mining shares and broad equities"),
        ):
            left = _signal_clauses(text, first, move)
            right = _signal_clauses(text, second, move)
            if any(a_end <= b or b_end <= a for a, a_end in left for b, b_end in right):
                signals.append((direction, reason))
    return signals[0] if len(signals) == 1 else ("", "")
