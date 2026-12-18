"""The data-quality report and the check of assumption B30 (summary bars).

Counts and percentages only: no labels, no model inputs, no metrics, no prices.
"""

from datetime import datetime

import numpy as np

from ml.data import integrity as it
from ml.data import timecheck
from ml.data.bars import Bars

EPOCH = datetime(1970, 1, 1)


def _minute(when: datetime) -> int:
    return int((when - EPOCH).total_seconds() // 60)


def _by_year(minutes: np.ndarray) -> dict[str, int]:
    values, counts = np.unique(it.years(minutes), return_counts=True)
    return {str(int(v)): int(c) for v, c in zip(values, counts, strict=True)}


def _hhmm(server_minutes: np.ndarray) -> dict[str, int]:
    values, counts = np.unique(server_minutes % 1440, return_counts=True)
    top = sorted(zip(values, counts, strict=True), key=lambda p: -p[1])[:5]
    return {f"{int(v) // 60:02d}:{int(v) % 60:02d}": int(c) for v, c in top}


def _nearest(times: np.ndarray, events: np.ndarray) -> np.ndarray:
    """Minutes from each time to the closest event (absolute)."""
    if not len(events):
        return np.full(len(times), np.iinfo(np.int64).max)
    pos = np.searchsorted(events, times)
    left = events[np.clip(pos - 1, 0, len(events) - 1)]
    right = events[np.clip(pos, 0, len(events) - 1)]
    return np.minimum(np.abs(times - left), np.abs(right - times))


def verify_summary_rule(bars: Bars, calendar, config) -> dict:
    """Assumption B30: a bar with VOL == 0 and TICKVOL > 5000 is a fake summary bar.

    Evidence: when and where the removed bars sit; whether any sits near a known High event
    (where real bars have huge tick volume); what their neighbours look like; and whether the rule
    leaves behind real news bars (VOL > 0, many ticks) and bars that look like summary bars."""
    p = config.data
    window = p["b30_event_window_minutes"]
    n = p["b30_neighbour_bars"]
    summary = (bars.flags & it.F_SUMMARY) != 0
    real = ~summary & bars.usable
    high = sorted(e.time_utc for e in calendar.events if e.importance == "High")
    events = np.array([_minute(t) for t in high], dtype=np.int64)
    covered = (events >= bars.ts_utc[0]) & (events <= bars.ts_utc[-1])
    events = events[covered]

    idx = np.flatnonzero(summary)
    ts = bars.ts_utc[idx]
    near = _nearest(ts, events) <= window
    rt, rtick = bars.ts_utc[real], bars.tick_volume[real].astype(float)
    rrange = (bars.high[real] - bars.low[real]).astype(float)

    pos = np.searchsorted(rt, ts)
    same = (pos < len(rt)) & (rt[np.clip(pos, 0, len(rt) - 1)] == ts)
    prev_ok = (pos > 0) & (rt[np.clip(pos - 1, 0, len(rt) - 1)] == ts - 1)
    nxt = pos + same
    next_ok = (nxt < len(rt)) & (rt[np.clip(nxt, 0, len(rt) - 1)] == ts + 1)

    ratio_tick, ratio_range = [], []
    for i, at in enumerate(pos):
        around = np.r_[max(at - n, 0) : at, int(nxt[i]) : min(int(nxt[i]) + n, len(rt))]
        if not len(around):
            continue
        ratio_tick.append(bars.tick_volume[idx[i]] / max(rtick[around].max(), 1))
        ratio_range.append(
            (bars.high[idx[i]] - bars.low[idx[i]]) / max(float(np.median(rrange[around])), 1e-9)
        )
    ratio_tick, ratio_range = np.array(ratio_tick), np.array(ratio_range)

    # what the rule leaves behind
    vol0 = (bars.volume == 0) & ~summary
    big_real = (bars.volume > 0) & (bars.tick_volume > config.market["summary_tick_volume"])
    midnight = (bars.ts_server % 1440) == 0
    big_real_near = _nearest(bars.ts_utc[big_real], events) <= window
    all_removed_one_time = len(idx) > 0 and len(np.unique(bars.ts_server[idx] % 1440)) == 1
    tick_multiple = p["b30_fake_tick_multiple"]
    share_fake = float((ratio_tick >= tick_multiple).mean()) if len(ratio_tick) else 0.0
    kept_vol0_max = int(bars.tick_volume[vol0].max()) if vol0.any() else 0
    removed_min = int(bars.tick_volume[idx].min()) if len(idx) else 0
    separation = removed_min / max(kept_vol0_max, 1)
    grid = it.OpenMinutes(int(bars.ts_utc[0]), int(bars.ts_utc[-1]), config.market)
    closed_share = _pct((~grid.is_open(ts)).sum(), len(ts))
    summary_only = bool(
        all_removed_one_time
        and not near.any()
        and share_fake >= 0.99
        and separation >= tick_multiple
    )
    return {
        "rule": f"VOL == 0 and TICKVOL > {config.market['summary_tick_volume']}",
        "removed": int(summary.sum()),
        "removed_per_year": _by_year(ts),
        "removed_server_time_of_day": _hhmm(bars.ts_server[idx]),
        "removed_sharing_a_minute_with_a_real_bar": int(same.sum()),
        "removed_in_closed_market_pct": closed_share,
        "removed_min_ticks": removed_min,
        "kept_vol0_bars_max_ticks": kept_vol0_max,
        "removed_min_ticks_over_kept_vol0_max_ticks": round(separation, 1),
        "removed_near_high_events": {
            "window_minutes": window,
            "high_events_in_data": int(len(events)),
            "count": int(near.sum()),
            "nearest_event_minutes_min": int(_nearest(ts, events).min()) if len(ts) else None,
        },
        "neighbours": {
            "note": "A summary bar sits at the start of the daily break, so the minute after it "
            "has no real bar by schedule; the surrounding bars below are the nearest real ones.",
            "previous_minute_has_a_real_bar_pct": _pct(prev_ok.sum(), len(idx)),
            "next_minute_has_a_real_bar_pct": _pct(next_ok.sum(), len(idx)),
            "ticks_vs_busiest_of_surrounding_bars_median": _median(ratio_tick),
            "ticks_at_least_multiple_of_surrounding_max_pct": _pct(
                (ratio_tick >= tick_multiple).sum(), len(ratio_tick)
            ),
            "multiple": tick_multiple,
            "range_vs_median_surrounding_range_median": _median(ratio_range),
            "surrounding_bars_each_side": n,
        },
        "left_in_the_data": {
            "vol0_with_few_ticks_per_year": _by_year(bars.ts_utc[vol0]),
            "vol0_at_server_midnight_kept": int((vol0 & midnight).sum()),
            "real_bars_over_the_tick_limit": int(big_real.sum()),
            "real_bars_over_the_tick_limit_near_high_events_pct": _pct(
                big_real_near.sum(), big_real.sum()
            ),
            "real_bars_over_the_tick_limit_per_year": _by_year(bars.ts_utc[big_real]),
        },
        "appears_to_remove_only_fake_bars": summary_only,
        "verdict_basis": (
            "all removed bars at one server time of day, none within the event window of a High "
            "event, at least 99% with ticks above the multiple of every surrounding bar, and "
            "the fewest ticks of a removed bar at least the multiple of the most ticks of any kept "
            "VOL==0 bar"
        ),
    }


def _pct(part, whole) -> float | None:
    return round(100 * float(part) / float(whole), 1) if whole else None


def _median(values: np.ndarray) -> float | None:
    return round(float(np.median(values)), 2) if len(values) else None


def yearly_counts(bars: Bars, config) -> tuple[dict, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Per UTC year: rows, summary bars removed, flags, gaps. Also the gaps themselves."""
    p = config.data
    year = it.years(bars.ts_utc)
    grid = it.OpenMinutes(int(bars.ts_utc[0]), int(bars.ts_utc[-1]), config.market)
    summary = (bars.flags & it.F_SUMMARY) != 0
    present = np.unique(bars.ts_utc[~summary])
    start, stop, missing = it.find_gaps(present, grid)
    gap_year = it.years(start)
    kinds = it.bucket(missing, p["gap_buckets"])
    labels = it.bucket_labels(p["gap_buckets"])
    summary_open = summary & grid.is_open(bars.ts_utc)
    # a removed bar's minute that no real bar covers is one more missing open minute
    covered = np.isin(bars.ts_utc, present)
    summary_gap_minutes = summary_open & ~covered

    out: dict[str, dict] = {}
    for y in np.unique(year):
        rows = year == y
        gaps = gap_year == y
        flagged = {
            name: int(((bars.flags[rows] & bit) != 0).sum())
            for bit, name in it.FLAG_NAMES.items()
            if bit != it.F_SUMMARY
        }
        out[str(int(y))] = {
            "raw_rows": int(rows.sum()),
            "summary_bars_removed": int((summary & rows).sum()),
            "usable_rows": int((bars.usable & rows).sum()),
            "flagged_rows": flagged,
            "flagged_rows_any": int(((bars.flags[rows] & ~np.uint8(it.F_SUMMARY)) != 0).sum()),
            "gap_events": int(gaps.sum()),
            "gap_missing_open_minutes": int(missing[gaps].sum()),
            "gap_events_by_missing_minutes": {
                label: int(((kinds == i) & gaps).sum()) for i, label in enumerate(labels)
            },
            "summary_bar_minutes_missing_in_open_hours": int((summary_gap_minutes & rows).sum()),
        }
    return out, (start, stop, missing)


def _months(minutes: np.ndarray) -> np.ndarray:
    return minutes.astype("datetime64[m]").astype("datetime64[M]").astype(np.int64)


def _level_break(months: np.ndarray, levels: np.ndarray, p: dict) -> dict | None:
    """The split of a monthly series (first month of the new level) that best separates two
    steady levels: the largest drop or rise of the mean of log levels between the segments,
    relative to the spread within them. Reported only if the two medians differ by at least
    ``tick_break_min_ratio``."""
    n, k = len(levels), p["tick_break_min_months"]
    if n < 2 * k:
        return None
    logs = np.log(levels)
    best = None
    for i in range(k, n - k + 1):
        a, b = logs[:i], logs[i:]
        spread = np.sqrt((a.var() * len(a) + b.var() * len(b)) / n) + 1e-9
        score = abs(a.mean() - b.mean()) / spread
        if best is None or score > best[0]:
            best = (score, i)
    score, i = best
    before, after = float(np.median(levels[:i])), float(np.median(levels[i:]))
    ratio = after / before
    if max(ratio, 1 / ratio) < p["tick_break_min_ratio"]:
        return None
    return {
        "first_month": str(np.datetime64(int(months[i]), "M")),
        "median_before": round(before, 1),
        "median_after": round(after, 1),
        "ratio_after_over_before": round(ratio, 2),
        "separation_score": round(float(score), 1),
    }


def tick_volume_diagnostic(bars: Bars, config) -> dict:
    """Median and 95th percentile of tick volume per bar in open-market minutes, per year and per
    month (2023-2025), and the structural break of the monthly level. Informational: tick volume
    is excluded from the model's features."""
    p = config.data
    keep = bars.usable & ((bars.flags & it.F_CLOSED_MARKET) == 0)
    ts, tick = bars.ts_utc[keep], bars.tick_volume[keep].astype(float)

    def stats(values: np.ndarray) -> dict:
        return {
            "bars": int(len(values)),
            "median": round(float(np.median(values)), 1),
            "p95": round(float(np.percentile(values, 95)), 1),
        }

    years = it.years(ts)
    per_year = {str(int(y)): stats(tick[years == y]) for y in np.unique(years)}
    month_id = _months(ts)
    per_month: dict[str, dict] = {}
    for m in np.unique(month_id):
        label = str(np.datetime64(int(m), "M"))
        if p["tick_diagnostic_months_from"] <= int(label[:4]) <= p["tick_diagnostic_months_to"]:
            per_month[label] = stats(tick[month_id == m])
    # the break is sought on the monthly series of the whole export (full months only)
    ids = np.unique(month_id)[1:-1]
    medians = np.array([np.median(tick[month_id == m]) for m in ids])
    p95s = np.array([np.percentile(tick[month_id == m], 95) for m in ids])
    recent = ids >= np.datetime64(f"{p['tick_break_search_from']}", "M").astype(np.int64)
    return {
        "unit": "tick volume per usable bar in open-market minutes",
        "structural_break_median_from_search_start": _level_break(ids[recent], medians[recent], p),
        "structural_break_p95_from_search_start": _level_break(ids[recent], p95s[recent], p),
        "search_start": p["tick_break_search_from"],
        "per_year": per_year,
        "per_month": per_month,
        "structural_break_median": _level_break(ids, medians, p),
        "structural_break_p95": _level_break(ids, p95s, p),
        "decision": "tick volume and VOL are excluded from model features",
    }


def clock_report(bars: Bars) -> dict:
    table = bars.clock_table
    return {
        "reference_zone": table.reference_zone,
        "periods": len(table.periods),
        "unexplained_changes": [str(p.start) for p in table.unexplained],
        "weeks_differing_from_reference_zone": sum(
            p.differs_from_reference_weeks for p in table.periods
        ),
        "weeks_total": sum(p.weeks for p in table.periods),
        "offsets_hours_seen": sorted({p.offset_hours for p in table.periods}),
        "reopen_days_agreeing_pct": _pct(
            sum(p.days_agreeing for p in table.periods), sum(p.days_used for p in table.periods)
        ),
        "matches_reference_zone": all(p.differs_from_reference_weeks == 0 for p in table.periods),
    }


def quality_report(bars: Bars, calendar, config, metadata: dict) -> tuple[dict, tuple]:
    per_year, gaps = yearly_counts(bars, config)
    first, last = bars.ts_utc[0], bars.ts_utc[-1]
    report = {
        "dataset": metadata,
        "rows": int(len(bars)),
        "rows_before_first_date_dropped": bars.dropped_before_first_date,
        "first_bar_utc": str(np.datetime64(int(first) * 60, "s")),
        "last_bar_utc": str(np.datetime64(int(last) * 60, "s")),
        "clock": clock_report(bars),
        "per_year": per_year,
        "totals": {
            key: sum(v[key] for v in per_year.values())
            for key in (
                "raw_rows",
                "summary_bars_removed",
                "usable_rows",
                "flagged_rows_any",
                "gap_events",
                "gap_missing_open_minutes",
            )
        },
        "summary_rule_b30": verify_summary_rule(bars, calendar, config),
        "time_check": timecheck.run(bars, calendar, config),
        "tick_volume_diagnostic": tick_volume_diagnostic(bars, config),
        "note": "Counts and percentages only. No labels, inputs or metrics.",
    }
    return report, gaps
