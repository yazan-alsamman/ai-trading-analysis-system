"""The numbers behind the figures of step E2c (notebook 00_data_and_score_config.ipynb). Pure
functions, tested in tests/trader/test_reporting.py; the notebook only calls them and plots.

Private data: the spread and the range ratios come from the pinned FxPro export when
TRADER_ANALYSIS_PRIVATE_DIR is set. Only aggregates leave here (monthly spread quantiles,
histogram counts of ratios); without the private folder the committed CSVs are read back, so the
notebook runs anywhere.
"""

import csv
import math
from collections import Counter
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from app.trader.market import spread_stats as ss
from app.trader.news import validation
from tools.trader_synth.reporting import FIGURES

STEP = "E2c"
NEW_YORK, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
RATIO_EDGES = (0.0, 0.5, 1.0, 1.2, 1.5, 2.0, 3.0, 5.0, 10.0, math.inf)
FIRST_E2B_EVENT = "E2001"  # the rows step E2b added (2016-01-19 to 2021-05-31)


def read_csv(name: str, figures: Path = FIGURES) -> list[dict]:
    with (figures / STEP / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


# --- spread -------------------------------------------------------------------------------------


def spread_month_rows(times, spreads, point: float) -> list[dict]:
    """Median and 90th percentile of the per-bar spread by UTC month, in dollars."""
    rows = ss.rows(ss.counts_by(times, spreads, point), point)
    return [
        {"month": r.period, "bars": r.bars, "median": r.median, "p90": r.p90}
        for r in rows
        if len(r.period) == 7
    ]


def spread_year_rows(times, spreads, point: float) -> list[dict]:
    rows = ss.rows(ss.counts_by(times, spreads, point), point)
    return [
        {"year": r.period, "bars": r.bars, "median": r.median, "p90": r.p90}
        for r in rows
        if len(r.period) == 4
    ]


def break_month(month_rows: list[dict]) -> str:
    medians = [float(r["median"]) for r in month_rows]
    return month_rows[ss.change_point(medians)]["month"]


# --- scoring curves -----------------------------------------------------------------------------

RENAMED = {"risk_cv": "lot_cv"}  # v2 name -> v1 name


def _curve(anchors: list[list[float]]) -> list[tuple[float, float]]:
    """The exact piecewise-linear curve: the anchors and a flat run beyond each end."""
    xs = [a[0] for a in anchors]
    span = xs[-1] - xs[0]
    left, right = xs[0] - 0.25 * span, xs[-1] + 0.25 * span
    return [(left, anchors[0][1]), *((x, y) for x, y in anchors), (right, anchors[-1][1])]


def scoring_curve_rows(v2_specs: dict, v1_specs: dict) -> list[dict]:
    """Per scored v2 feature: its curve, and v1's where the anchors changed."""
    rows = []
    for name, spec in v2_specs.items():
        old = v1_specs.get(RENAMED.get(name, name))
        changed = old is not None and old["anchors"] != spec["anchors"]
        for x, y in _curve(spec["anchors"]):
            rows.append({"feature": name, "axis": spec["axis"], "version": "v2", "value": x,
                         "points": y, "changed": changed})  # fmt: skip
        if changed:
            for x, y in _curve(old["anchors"]):
                rows.append({"feature": name, "axis": spec["axis"], "version": "v1",
                             "value": x, "points": y, "changed": True})  # fmt: skip
    return rows


# --- calendar -----------------------------------------------------------------------------------


def high_event_rows(calendar, counted: set[str]) -> list[dict]:
    """High events per New York year and series, and whether news_entry_rate counts the series."""
    found = Counter(
        (e.code, e.time_utc.replace(tzinfo=UTC).astimezone(NEW_YORK).year)
        for e in calendar.events
        if e.importance == "High"
    )
    codes = sorted({c for c, _ in found})
    years = sorted({y for _, y in found})
    return [
        {"series": c, "year": y, "events": found.get((c, y), 0), "counted": c in counted}
        for c in codes
        for y in years
    ]


# --- range ratios -------------------------------------------------------------------------------


def e2b_events(calendar) -> list[tuple[str, str, object]]:
    """(event id, code, New York local time) of the events step E2b added and checked."""
    return [
        (
            e.event_id,
            e.code,
            e.time_utc.replace(tzinfo=UTC).astimezone(NEW_YORK).replace(tzinfo=None),
        )
        for e in calendar.events
        if e.event_id >= FIRST_E2B_EVENT
    ]


def ratio_histogram_rows(ratios: list[validation.Ratio]) -> list[dict]:
    """Counts of ratios per series and bin [low, high), plus the events not checked."""
    rows = []
    for code in sorted({r.code for r in ratios}):
        own = [r for r in ratios if r.code == code]
        for low, high in zip(RATIO_EDGES, RATIO_EDGES[1:], strict=False):
            count = sum(r.ratio is not None and low <= r.ratio < high for r in own)
            rows.append({"series": code, "bin_low": low, "bin_high": high, "events": count})
        rows.append({"series": code, "bin_low": "not checked", "bin_high": "",
                     "events": sum(r.ratio is None for r in own)})  # fmt: skip
    return rows


def ratio_share_above(rows: list[dict], threshold: float = 2.0) -> dict[str, float]:
    """Share of checked events with a ratio at or above ``threshold`` (a bin edge), by series."""
    shares = {}
    for code in sorted({r["series"] for r in rows}):
        checked = [r for r in rows if r["series"] == code and r["bin_low"] != "not checked"]
        total = sum(int(r["events"]) for r in checked)
        above = sum(int(r["events"]) for r in checked if float(r["bin_low"]) >= threshold)
        shares[code] = above / total if total else math.nan
    return shares


def reference_period(settings: dict) -> tuple[date, date]:
    return (
        date.fromisoformat(settings["reference_spread_from"]),
        date.fromisoformat(settings["reference_spread_to"]),
    )
