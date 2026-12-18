"""The versioned provisional values (``config/rules_v1.toml``)."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "rules_v1.toml"


@dataclass(frozen=True)
class CategoryRule:
    name: str
    patterns: tuple[re.Pattern[str], ...]
    deal_types: frozenset[str]


@dataclass(frozen=True)
class RulesConfig:
    version: str
    balance_tolerance: float
    profit_tolerance: float
    contract_size_tolerance: float
    contract_size_digits: int
    reversal_window_days: int
    categories: tuple[CategoryRule, ...]  # in matching order
    rules: dict  # [rules]: thresholds of M01-M14
    severity: dict  # [severity]
    messages: dict  # [messages]: the sentence shown to the trader
    profile: dict  # [profile]: thresholds of the behavioural labels
    market: dict  # [market]: candles and offset estimation
    context: dict  # [context]: chart context rules C01-C05 and hindsight notes A01-A02
    report: dict  # [report]: what goes into the report JSON
    upload: dict  # [upload]: limits for files from the public


def load_config(path: Path = DEFAULT_PATH) -> RulesConfig:
    with path.open("rb") as file:
        data = tomllib.load(file)
    tolerances, cash_flows = data["tolerances"], data["cash_flows"]
    return RulesConfig(
        version=data["version"],
        rules=data["rules"],
        severity=data["severity"],
        messages=data["messages"],
        profile=data["profile"],
        market=data["market"],
        context=data["context"],
        report=data["report"],
        upload=data["upload"],
        balance_tolerance=tolerances["balance"],
        profit_tolerance=tolerances["profit"],
        contract_size_tolerance=tolerances["contract_size"],
        contract_size_digits=tolerances["contract_size_digits"],
        reversal_window_days=cash_flows["reversal_window_days"],
        categories=tuple(
            CategoryRule(
                name=entry["name"],
                patterns=tuple(re.compile(p, re.IGNORECASE) for p in entry["patterns"]),
                deal_types=frozenset(entry.get("deal_types", ())),
            )
            for entry in cash_flows["category"]
        ),
    )
