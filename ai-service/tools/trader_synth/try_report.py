"""Try an MT5 report by hand: a short plain-English summary of what the analysis finds.

A developer tool, not part of the product: nothing in app/ imports it.

    .\\.venv\\Scripts\\python -m tools.trader_synth.try_report <report .html or .xlsx> [--json OUT]

Candles come from TRADER_ANALYSIS_PRIVATE_DIR (if set and the export is there), the news calendar
from data/calendar. Without candles it still runs and says what is unavailable. ``--json OUT``
also writes the full report JSON; OUT must be outside the repository so that nothing private is
ever created in it.
"""

import argparse
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from app.trader.analysis import Sources, analyse, dumps, validate_report
from app.trader.ledger.config import load_config
from app.trader.market import FxProCsvSource
from app.trader.news import load_calendar
from app.trader.report.errors import ReportParseError

REPO_ROOT = Path(__file__).resolve().parents[3]
SEVERITY_ORDER = ["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
MAX_POSITIONS_LISTED = 40
CONTEXT_RULES = ["C01", "C02", "C03", "C04", "C05", "A01", "A02"]


def _inside_repo(path: Path) -> bool:
    return path.resolve().is_relative_to(REPO_ROOT.resolve())


def _sources() -> tuple[Sources, list[str]]:
    """Candles and calendar if they can be found, and a line for each one that cannot."""
    notes: list[str] = []
    candles = None
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    config = load_config()
    if not folder:
        notes.append("candles unavailable: TRADER_ANALYSIS_PRIVATE_DIR is not set")
    else:
        candles = FxProCsvSource.pinned(Path(folder), config.market)
        if candles is None:
            notes.append("candles unavailable: no candle export in TRADER_ANALYSIS_PRIVATE_DIR")
    calendar = None
    try:
        calendar = load_calendar()
    except Exception as error:  # a missing or broken calendar must not stop the tool
        notes.append(f"news calendar unavailable: {error}")
    name = "fxpro export" if candles is not None else "none"
    return Sources(candles, calendar, name), notes


def _file_section(report: dict, path: Path, notes: list[str]) -> list[str]:
    s, q = report["input_summary"], report["data_quality"]
    c, p = s["counts"], s["period"]
    lines = [
        "FILE",
        f"  {path.name}: {s['report_format']}, language profile {s['language_profile']}",
        f"  account {s['account_masked']} "
        f"({s['currency']}, {s['account_type']}, {s['margin_mode']})",
        f"  period {p['first_deal']} to {p['last_deal']} ({p['basis']})",
        f"  {c['positions_closed']} closed positions, {c['positions_open']} open, "
        f"{c['orders']} orders, {c['deals']} deals, {c['working_orders']} working orders",
    ]
    periods = q["time_offsets"]
    if periods:
        for o in periods:
            where = f"{o['offset']:+d} h" if o.get("offset") is not None else "not resolved"
            lines.append(
                f"  clock offset ({o['name']}): {where}, confidence {o['confidence']}, "
                f"{o['fills']} fills checked"
            )
    else:
        lines.append("  clock offset: not estimated (no candles)")
    lines += [f"  note: {n}" for n in notes]
    issues = [i for i in q["issues"] if i.get("severity") != "info"]
    info = len(q["issues"]) - len(issues)
    lines.append(f"  issues: {len(issues)} warning(s)/error(s)" if issues else "  issues: none")
    lines += [f"    - {i.get('severity', '')}: {i.get('message', i)}" for i in issues[:10]]
    if len(issues) > 10:
        lines.append(f"    ... and {len(issues) - 10} more")
    if info:
        lines.append(f"  ({info} informational note(s) in the JSON)")
    return lines


def _rules_section(report: dict) -> list[str]:
    results = report["rules"]["results"]
    trades = {t["position"]: t for t in report["trades"]}
    by_rule: dict[str, list[dict]] = defaultdict(list)
    for hit in results:
        by_rule[hit["rule"]].append(hit)
    lines = ["RULES"]
    if not by_rule:
        lines.append("  no rule hit")
    for rule in sorted(by_rule):
        hits = by_rule[rule]
        tickets = {t for h in hits for t in h["scope"]["positions"]}
        days = {h["scope"]["day"] for h in hits if h["scope"].get("day")}
        worst = max((h["severity"] for h in hits), key=SEVERITY_ORDER.index)
        what = f"{len(tickets)} position(s)" if tickets else f"{len(days)} day(s)"
        lines.append(f"  {rule}: {what}, highest severity {worst}")
    rules_of: dict[int, set[str]] = defaultdict(set)
    for hit in results:
        for ticket in hit["scope"]["positions"]:
            rules_of[ticket].add(hit["rule"])
    if rules_of:
        lines.append("  positions with hits:")
    for ticket in sorted(rules_of, key=lambda t: _entry_time(trades.get(t)))[:MAX_POSITIONS_LISTED]:
        t = trades.get(ticket)
        if t is None:
            lines.append(f"    {ticket}: {', '.join(sorted(rules_of[ticket]))}")
            continue
        lines.append(
            f"    {ticket} {t['side']} {t['volume']:g} lots, entry {_entry_time(t)}: "
            f"{', '.join(sorted(rules_of[ticket]))}"
        )
    if len(rules_of) > MAX_POSITIONS_LISTED:
        lines.append(f"    ... and {len(rules_of) - MAX_POSITIONS_LISTED} more positions")
    return lines


def _entry_time(trade: dict | None) -> str:
    if not trade or not trade["entries"]:
        return ""
    return str(trade["entries"][0]["time_report"]).replace("T", " ")


def _profile_section(report: dict) -> list[str]:
    overall = report["profile"]["overall"]
    needed: dict[str, list[str]] = defaultdict(list)
    for item in report["insufficient_evidence"]:
        if item.get("source") == "profile" and item.get("window") == "all":
            needed[item["item"]].extend(item.get("needed", []))
    style = overall["style"]
    lines = ["PROFILE", f"  {overall['trades']} trades in the window"]
    value = style.get("value")
    lines.append(
        f"  style: {value}" if style["status"] == "shown" and value else f"  style: {_words(style)}"
    )
    for name, label in overall["labels"].items():
        line = f"  {name.replace('_', ' ')}: {_words(label)}"
        missing = label.get("missing") or needed.get(name)
        if missing and label["status"] in ("insufficient_evidence", "not_shown"):
            line += " - " + "; ".join(dict.fromkeys(missing))
        lines.append(line)
    return lines


def _words(label: dict) -> str:
    return {
        "shown": "shown",
        "not_shown": "not shown",
        "insufficient_evidence": "insufficient evidence",
        "suppressed": "suppressed (another label covers it)",
    }.get(label["status"], label["status"].replace("_", " "))


def _context_section(report: dict) -> list[str]:
    hits: Counter = Counter()
    unavailable: Counter = Counter()
    for trade in report["trades"]:
        for result in trade["at_entry"]["results"]:
            hits[result["rule"]] += 1
        for status in [*trade["at_entry"]["statuses"], *trade["after_the_trade"]["statuses"]]:
            unavailable[status["rule"]] += 1
    lines = ["CONTEXT (market conditions at entry, and what happened after)"]
    for rule in CONTEXT_RULES:
        extra = f" ({unavailable[rule]} not assessable)" if unavailable[rule] else ""
        lines.append(f"  {rule}: {hits[rule]} hit(s){extra}")
    return lines


def summarise(report: dict, path: Path, notes: list[str], seconds: float) -> str:
    blocks = [
        _file_section(report, path, notes),
        _rules_section(report),
        _profile_section(report),
        _context_section(report),
        [f"run time: {seconds:.1f} s"],
    ]
    return "\n\n".join("\n".join(b) for b in blocks)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="python -m tools.trader_synth.try_report", description=__doc__
    )
    parser.add_argument("report", type=Path, help="an MT5 Trade History Report (.html or .xlsx)")
    parser.add_argument("--json", type=Path, metavar="OUT", help="also write the full report JSON")
    args = parser.parse_args(argv)

    if args.json is not None and _inside_repo(args.json):
        print(f"Refusing to write {args.json}: it is inside the repository. Use a path outside.")
        return 2
    if not args.report.is_file():
        print(f"No such file: {args.report}")
        return 2

    started = time.perf_counter()
    sources, notes = _sources()
    try:
        report = analyse(args.report.read_bytes(), sources, load_config(), datetime.now())
    except ReportParseError as error:
        print(f"This file could not be read as an MT5 report: {error}")
        return 1
    problems = validate_report(report)
    if problems:
        notes.append(f"the report JSON did not pass its schema ({len(problems)} problem(s))")
    print(summarise(report, args.report, notes, time.perf_counter() - started))
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(dumps(report), encoding="utf-8")
        print(f"\nfull report JSON written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
