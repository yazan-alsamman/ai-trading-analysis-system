"""Golden snapshots of the report JSON for every anonymised fixture (a developer tool).

    .\\.venv\\Scripts\\python -m tools.trader_synth.snapshots   # regenerate tests/trader/snapshots

Needs TRADER_ANALYSIS_PRIVATE_DIR (the candles). Regenerating is a deliberate act: it says the
new output is the intended one. The tests compare against these files; they never write them.

What is stored: the report JSON with the generation time fixed and the "candles" section replaced
by its SHA-256 (FxPro price data is never copied into the repository). Nothing else is removed.
"""

import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from app.trader.analysis import Sources, analyse, dumps
from app.trader.ledger.config import load_config
from app.trader.market import FxProCsvSource
from app.trader.news import load_calendar

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "trader" / "fixtures" / "mt5_reports"
SNAPSHOTS = ROOT / "tests" / "trader" / "snapshots"
FIXED_TIME = datetime(2026, 12, 18, 12, 0, 0)  # the report's generation time, fixed


def fixture_names() -> list[str]:
    return sorted(p.name for p in FIXTURES.iterdir() if p.suffix in (".html", ".xlsx"))


def sources() -> Sources | None:
    """The private candles and the calendar; None when the private folder is not set up."""
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    if not folder:
        return None
    candles = FxProCsvSource.pinned(Path(folder), load_config().market)
    if candles is None:
        return None
    return Sources(candles, load_calendar(), "fxpro export")


def normalised(name: str, found: Sources) -> dict:
    report = analyse((FIXTURES / name).read_bytes(), found, load_config(), generated_at=FIXED_TIME)
    candles = dumps(report["candles"]).encode("utf-8")
    report["candles"] = {"sha256": hashlib.sha256(candles).hexdigest()}
    return report


def snapshot_path(name: str) -> Path:
    return SNAPSHOTS / f"{name}.json"


def text_of(report: dict) -> str:
    return json.dumps(report, indent=1, ensure_ascii=False) + "\n"


def differences(old, new, path: str = "", out: list[str] | None = None, limit: int = 40):
    """Readable differences, with trades named by position and rules by id."""
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(old, dict) and isinstance(new, dict):
        for key in dict.fromkeys([*old, *new]):
            if key not in old:
                out.append(f"{path}/{key}: added")
            elif key not in new:
                out.append(f"{path}/{key}: removed")
            else:
                differences(old[key], new[key], f"{path}/{key}", out, limit)
    elif isinstance(old, list) and isinstance(new, list):
        name = _identity
        olds, news = (
            {name(x, i): x for i, x in enumerate(old)},
            {name(x, i): x for i, x in enumerate(new)},
        )
        for key in dict.fromkeys([*olds, *news]):
            if key not in olds:
                out.append(f"{path}[{key}]: added")
            elif key not in news:
                out.append(f"{path}[{key}]: removed")
            else:
                differences(olds[key], news[key], f"{path}[{key}]", out, limit)
    elif old != new:
        out.append(f"{path}: {str(old)[:80]} -> {str(new)[:80]}")
    return out[:limit]


def _identity(item, index: int) -> str:
    """A stable name for a list item: a trade's position, a rule hit's id, else its index."""
    if isinstance(item, dict):
        for key in ("id", "position", "window", "item", "name", "offset"):
            if key in item and not isinstance(item[key], (dict, list)):
                return (
                    f"{key}={item[key]}#{index}"
                    if key in ("window", "item")
                    else f"{key}={item[key]}"
                )
        if "rule" in item:
            return f"{item['rule']}@{item.get('ticket', index)}"
    return str(index)


def main() -> int:
    found = sources()
    if found is None:
        print("TRADER_ANALYSIS_PRIVATE_DIR must point to the folder with the candle export.")
        return 2
    SNAPSHOTS.mkdir(exist_ok=True)
    for name in fixture_names():
        text = text_of(normalised(name, found))
        snapshot_path(name).write_text(text, encoding="utf-8", newline="\n")
        print(f"{name}: {len(text):,} characters")
    return 0


if __name__ == "__main__":
    sys.exit(main())
