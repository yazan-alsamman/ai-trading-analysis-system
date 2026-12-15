"""Gold's reaction size to scheduled US news: the data layer (docs/news/PREREG_NEWS_REVISED.md).

    python -m app research news-impact build --calendar PATH --minutes PATH [--period development]

This module holds what the registration fixes before any model: release clusters and their lead
event (§4), the gates G1-G4 that read prices only around releases (§3), the targets (§5.1), the
stage A / B / C inputs (§5.2-§5.4, without the M3 and FOMC-tone columns, which join later), the
placebo times (§7.3) and the walk-forward windows with purge and embargo (§2, §7). It fits no
model and computes no loss. Models, pass rules and the run come in a later commit, after Fadi has
chosen how the walk-forward years already seen are treated (§13, disclosure of 2026-12-01).

Inputs are frames, so every rule is tested on synthetic data:

- ``minutes``: 1-minute bid bars indexed by ``ts_utc`` (UTC, bar open) with ``open high low
  close`` and ``spread`` in price units; missing minutes are simply absent.
- ``calendar``: rows of ``app.discovery.calendar.read`` (``ts_utc currency event importance
  actual forecast``).

Every feature uses only information known before its stage's time; the tests append future bars
and future releases and check that nothing before them changes."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
MIN = pd.Timedelta(minutes=1)
WINDOWS = (15, 60)

LEAD_PRIORITY = (  # §4, in this order
    "Fed Interest Rate Decision",
    "Nonfarm Payrolls",
    "Core CPI m/m",
    "CPI m/m",
    "Core PCE Price Index m/m",
    "GDP q/q",
    "Retail Sales m/m",
    "ISM Manufacturing PMI",
    "ISM Non-Manufacturing PMI",
    "Durable Goods Orders m/m",
    "Initial Jobless Claims",
)
USD_SIGN = {  # Appendix A: +1 = actual above forecast is USD-positive
    "Nonfarm Payrolls": 1,
    "Unemployment Rate": -1,
    "Average Hourly Earnings m/m": 1,
    "ADP Nonfarm Employment Change": 1,
    "Initial Jobless Claims": -1,
    "JOLTS Job Openings": 1,
    "CPI m/m": 1,
    "Core CPI m/m": 1,
    "CPI y/y": 1,
    "PPI m/m": 1,
    "Core PPI m/m": 1,
    "Core PCE Price Index m/m": 1,
    "GDP q/q": 1,
    "Retail Sales m/m": 1,
    "Core Retail Sales m/m": 1,
    "Durable Goods Orders m/m": 1,
    "ISM Manufacturing PMI": 1,
    "ISM Non-Manufacturing PMI": 1,
    "CB Consumer Confidence Index": 1,
    "Prelim UoM Consumer Sentiment": 1,
    "Building Permits": 1,
    "Housing Starts": 1,
    "Fed Interest Rate Decision": 1,
    "Trade Balance": 1,
}
FOMC = "Fed Interest Rate Decision"
SEP_MONTHS = (3, 6, 9, 12)
NON_USD = ("EUR", "GBP", "JPY", "CNY")
MIN_HISTORY = 8  # §5.2, §5.3: at least 8 past releases


# ------------------------------------------------------------------------------- §4 clusters


class EventNameError(ValueError):
    """A configured event name is missing from the calendar (§4: fail, never fall back)."""


def check_names(calendar: pd.DataFrame, importance: int = 3) -> None:
    usd = calendar.loc[calendar.currency.eq("USD") & calendar.importance.ge(importance), "event"]
    present = set(usd)
    missing = [n for n in LEAD_PRIORITY if n not in present]
    if missing:
        raise EventNameError(f"lead events not in the calendar: {missing}")


def lead_event(events: set[str]) -> str:
    for name in LEAD_PRIORITY:
        if name in events:
            return name
    return sorted(events)[0]


def clusters(calendar: pd.DataFrame, importance: int = 3) -> pd.DataFrame:
    """One row per USD release minute of the given importance or higher (§4).

    Columns: ``t0`` (minute open, UTC), ``events`` (sorted tuple), ``lead``, ``n_releases``,
    ``n_high`` (importance 3), ``fomc``, ``fomc_sep``, ``overlap_60`` (another in-scope cluster in
    (t0, t0+60m), not counting an FOMC cluster's own press conference), ``non_usd`` (a high
    EUR/GBP/JPY/CNY release in [t0-15m, t0+60m))."""
    cal = calendar.assign(minute=calendar.ts_utc.dt.floor("min"))
    scope = cal[cal.currency.eq("USD") & cal.importance.ge(importance)]
    g = scope.groupby("minute")
    out = pd.DataFrame(
        {
            "events": g.event.agg(lambda s: tuple(sorted(set(s)))),
            "n_releases": g.size(),
            "n_high": g.importance.agg(lambda s: int((s == 3).sum())),
        }
    )
    out.index.name = "t0"
    out = out.reset_index()
    out["lead"] = out.events.map(lambda e: lead_event(set(e)))
    out["fomc"] = out.lead.eq(FOMC)
    out["fomc_sep"] = out.fomc & out.t0.dt.month.isin(SEP_MONTHS)
    gap = out.t0.shift(-1) - out.t0
    out["overlap_60"] = gap.lt(pd.Timedelta(minutes=60)).fillna(False) & ~out.fomc
    high_other = cal[cal.currency.isin(NON_USD) & cal.importance.eq(3)].minute.sort_values()
    other = high_other.dt.tz_convert(None).to_numpy()
    start = (out.t0 - pd.Timedelta(minutes=15)).dt.tz_convert(None).to_numpy()
    lo = np.searchsorted(other, start, side="left")
    end = (out.t0 + pd.Timedelta(minutes=60)).dt.tz_convert(None).to_numpy()
    hi = np.searchsorted(other, end, side="left")
    out["non_usd"] = hi > lo
    return out


# ------------------------------------------------------------------------------- §3 gates


def window(minutes: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Bars with open in [start, end) (``minutes`` sorted by time)."""
    idx = minutes.index
    return minutes.iloc[idx.searchsorted(start, "left") : idx.searchsorted(end, "left")]


def g3(minutes: pd.DataFrame, t0: pd.Timestamp) -> dict:
    """G3: at most one missing minute in [t0-60m, t0+60m) and all 21 bars in [t0-10m, t0+10m]."""
    outer = len(window(minutes, t0 - 60 * MIN, t0 + 60 * MIN))
    central = len(window(minutes, t0 - 10 * MIN, t0 + 11 * MIN))
    release_bar = t0 in minutes.index
    return {
        "missing_outer": 120 - outer,
        "central_complete": central == 21,
        "release_bar": bool(release_bar),
        "ok": (120 - outer) <= 1 and central == 21,
        "ok_original": (120 - outer) <= 1,  # sensitivity: the original outer rule alone
        "ok_release_bar": (120 - outer) <= 1 and bool(release_bar),
    }


def g1_peak(minutes: pd.DataFrame, t0: pd.Timestamp) -> dict:
    """G1 descriptive: offset (minutes) of the unique largest high-low in [t0-10m, t0+10m].

    Incomplete windows and ties return ``offset = None`` with the reason."""
    w = window(minutes, t0 - 10 * MIN, t0 + 11 * MIN)
    if len(w) != 21:
        return {"offset": None, "reason": "incomplete"}
    rng = (w.high - w.low).to_numpy()
    top = np.flatnonzero(rng == rng.max())
    if len(top) > 1:
        return {"offset": None, "reason": "tie"}
    return {"offset": int(top[0]) - 10, "reason": ""}


def g2_flags(minutes: pd.DataFrame, min_ticks: int = 1000) -> pd.Series:
    """G2: top-of-hour bars followed by a 60-minute gap, tick volume >= ``min_ticks``, zero spread
    (hourly bars recorded as minutes). Needs ``tick_volume``."""
    ts = minutes.index.to_series()
    next_gap = ts.shift(-1) - ts
    return (
        ts.dt.minute.eq(0)
        & next_gap.eq(pd.Timedelta(minutes=60))
        & minutes.tick_volume.ge(min_ticks)
        & minutes.spread.eq(0)
    )


def sparse_days(minutes: pd.DataFrame, max_median_gap: int = 30) -> pd.Index:
    """G2: UTC days whose median within-day gap between bars is >= ``max_median_gap`` minutes."""
    ts = minutes.index.to_series()
    gaps = ts.groupby(ts.dt.floor("D")).diff().dt.total_seconds() / 60
    med = gaps.groupby(ts.dt.floor("D")).median()
    return med.index[med >= max_median_gap]


def g4_coverage(calendar: pd.DataFrame, importance: int = 3) -> pd.DataFrame:
    """G4: per event and year, share of releases with a numeric forecast, and share with
    forecast exactly equal to actual."""
    usd = calendar[calendar.currency.eq("USD") & calendar.importance.ge(importance)].copy()
    usd["year"] = usd.ts_utc.dt.year
    usd["has_forecast"] = usd.forecast.notna() & usd.actual.notna()
    usd["equal"] = usd.has_forecast & usd.forecast.eq(usd.actual)
    g = usd.groupby(["event", "year"])
    return pd.DataFrame(
        {"releases": g.size(), "coverage": g.has_forecast.mean(), "equal_share": g.equal.mean()}
    )


# ------------------------------------------------------------------------------- §5.1 targets


def reference_close(minutes: pd.DataFrame, t0: pd.Timestamp) -> float:
    """P: close of the last bar before t0 (the bar opening at t0-1m must exist)."""
    prev = t0 - MIN
    return float(minutes.close.loc[prev]) if prev in minutes.index else np.nan


def targets(minutes: pd.DataFrame, t0: pd.Timestamp) -> dict:
    """y_W = log(range over [t0, t0+W) / P); second readout log(|close(t0+W-1m) - P| / P);
    E3 signed returns over 1 and 15 minutes; E4 log range over [t0+5m, t0+60m) / P."""
    p = reference_close(minutes, t0)
    out: dict[str, float] = {"P": p}
    for w in WINDOWS:
        bars = window(minutes, t0, t0 + w * MIN)
        rng = bars.high.max() - bars.low.min() if len(bars) else np.nan
        out[f"y{w}"] = _log(rng / p)
        last = t0 + (w - 1) * MIN
        move = abs(minutes.close.loc[last] - p) if last in minutes.index else np.nan
        out[f"y{w}_close"] = _log(move / p)
    for w in (1, 15):
        last = t0 + (w - 1) * MIN
        out[f"ret{w}"] = (
            float(np.log(minutes.close.loc[last] / p)) if last in minutes.index else np.nan
        )
    e4 = window(minutes, t0 + 5 * MIN, t0 + 60 * MIN)
    out["y_e4"] = _log((e4.high.max() - e4.low.min()) / p) if len(e4) else np.nan
    return out


def _log(x: float) -> float:
    return float(np.log(x)) if np.isfinite(x) and x > 0 else np.nan


# ------------------------------------------------------------------------------- §5.2 stage A


def realised_var(closes: pd.Series) -> float:
    r = np.diff(np.log(closes.to_numpy()))
    return float((r**2).sum()) if len(r) else np.nan


def atr_15m(minutes: pd.DataFrame, t0: pd.Timestamp, n: int = 14) -> float:
    """ATR(n) of 15-minute bars that closed at or before t0 (Wilder's simple start: mean TR)."""
    hist = window(minutes, t0 - pd.Timedelta(days=5), t0)  # enough for 15 closed bars
    bars = hist.resample("15min", label="left", closed="left").agg(
        {"high": "max", "low": "min", "close": "last"}
    )
    bars = bars.dropna()
    bars = bars.loc[bars.index + pd.Timedelta(minutes=15) <= t0]
    if len(bars) < n + 1:
        return np.nan
    prev = bars.close.shift(1)
    tr = pd.concat(
        [bars.high - bars.low, (bars.high - prev).abs(), (bars.low - prev).abs()], axis=1
    )
    return float(tr.max(axis=1).iloc[-n:].mean())


def prev_ny_day(t0: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """[start, end) in UTC of the New York calendar day before t0's New York day."""
    day = t0.tz_convert(NY).normalize()
    start = (day - pd.Timedelta(days=1)).tz_convert("UTC")
    return start, day.tz_convert("UTC")


def stage_a(minutes: pd.DataFrame, rows: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Stage A inputs for each cluster in ``rows`` (columns of ``clusters``).

    ``history`` holds past outcomes as ``lead``, ``t0`` and ``y60``; for each row only outcomes
    whose 60-minute window had closed by t0 are used (median of at least 8, else a flag)."""
    feats = []
    hist = history.assign(closed=history.t0 + 60 * MIN).sort_values("closed")
    for r in rows.itertuples(index=False):
        t0 = r.t0
        p = reference_close(minutes, t0)
        hour = window(minutes, t0 - 60 * MIN, t0)
        d0, d1 = prev_ny_day(t0)
        pre15 = window(minutes, t0 - 15 * MIN, t0)
        past = hist.loc[hist.closed.le(t0) & hist.lead.eq(r.lead), "y60"].dropna()
        ny = t0.tz_convert(NY)
        feats.append(
            {
                "t0": t0,
                "lead": r.lead,
                "n_releases": r.n_releases,
                "n_high": r.n_high,
                "fomc": r.fomc,
                "fomc_sep": r.fomc_sep,
                "log_rv_hour": _log(realised_var(hour.close)),
                "log_rv_prev_day": _log(realised_var(window(minutes, d0, d1).close)),
                "log_atr_p": _log(atr_15m(minutes, t0) / p),
                "spread_p": float(pre15.spread.mean() / p) if len(pre15) else np.nan,
                "hour_ny": ny.hour + ny.minute / 60,
                "weekday": ny.weekday(),
                "past_median_y60": float(past.median()) if len(past) >= MIN_HISTORY else np.nan,
                "no_history": len(past) < MIN_HISTORY,
                "non_usd": r.non_usd,
            }
        )
    return pd.DataFrame(feats)


# ------------------------------------------------------------------------------- §5.3 stage B


def surprise_z(calendar: pd.DataFrame) -> pd.DataFrame:
    """z = (actual - forecast) / sd of the event's past surprises (expanding, past only, >= 8)."""
    c = calendar[calendar.currency.eq("USD")].sort_values("ts_utc", kind="stable").copy()
    c["surprise"] = c.actual - c.forecast
    sd = c.groupby("event").surprise.transform(
        lambda s: s.shift(1).expanding().std(ddof=1).where(s.shift(1).expanding().count() >= 8)
    )
    c["z"] = c.surprise / sd
    c.loc[~np.isfinite(c.z), "z"] = np.nan
    return c[["ts_utc", "event", "surprise", "z"]]


def stage_b(rows: pd.DataFrame, z: pd.DataFrame) -> pd.DataFrame:
    """Cluster z features: lead z, max |z|, net USD z = sum(sign x z) over Appendix A events."""
    zz = z.assign(minute=z.ts_utc.dt.floor("min"))
    out = []
    for r in rows.itertuples(index=False):
        here = zz[zz.minute.eq(r.t0) & zz.event.isin(r.events)]
        lead = here.loc[here.event.eq(r.lead), "z"]
        signed = here[here.event.isin(USD_SIGN)].dropna(subset=["z"])
        net = float((signed.event.map(USD_SIGN) * signed.z).sum()) if len(signed) else np.nan
        out.append(
            {
                "t0": r.t0,
                "z_lead": float(lead.iloc[0]) if len(lead) and lead.notna().iloc[0] else np.nan,
                "z_max_abs": float(here.z.abs().max()) if here.z.notna().any() else np.nan,
                "z_net_usd": net,
                "z_net_usd_abs": abs(net) if np.isfinite(net) else np.nan,
                "z_missing": not here.z.notna().any(),
            }
        )
    return pd.DataFrame(out)


# ------------------------------------------------------------------------------- §5.4 stage C


def stage_c(minutes: pd.DataFrame, t0: pd.Timestamp) -> dict:
    """First five completed bars (opens t0 .. t0+4m), known at t0+5m. P = close at t0-1m."""
    p = reference_close(minutes, t0)
    bars = window(minutes, t0, t0 + 5 * MIN)
    if len(bars) != 5 or not np.isfinite(p):
        return {"c_log_range5": np.nan, "c_log_move5": np.nan, "c_available": False}
    rng = bars.high.max() - bars.low.min()
    move = abs(bars.close.iloc[-1] - p)
    return {
        "c_log_range5": _log(rng / p),
        "c_log_move5": _log(move / p),
        "c_available": True,
        "c_zero_range": rng == 0,
        "c_zero_move": move == 0,
    }


# ------------------------------------------------------------------------------- §7.3 placebo


def placebo_times(rows: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Same New York clock time and weekday 1 and 2 weeks before each cluster, kept only when no
    USD importance-2/3 release falls in [t, t+60m)."""
    usd = calendar[calendar.currency.eq("USD") & calendar.importance.ge(2)].ts_utc
    times = np.sort(usd.dt.floor("min").dt.tz_convert(None).to_numpy())
    out = []
    for r in rows.itertuples(index=False):
        local = r.t0.tz_convert(NY)
        for weeks in (1, 2):
            wall = local.tz_localize(None) - pd.Timedelta(weeks=weeks)  # same NY clock time
            t = wall.tz_localize(NY)
            t = t.tz_convert("UTC")
            lo = np.searchsorted(times, t.tz_convert(None).to_datetime64(), side="left")
            hi = np.searchsorted(
                times, (t + 60 * MIN).tz_convert(None).to_datetime64(), side="left"
            )
            out.append({"t0_real": r.t0, "weeks": weeks, "t0": t, "clean": bool(hi == lo)})
    return pd.DataFrame(out)


# ------------------------------------------------------------------------------- §2 / §7 splits


@dataclass(frozen=True)
class Fold:
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    train_end: pd.Timestamp  # clusters whose 60-minute window ended at least 1 day before


def walk_forward(start: str, end: str, months: int = 6, embargo_days: int = 1) -> list[Fold]:
    s, e = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    folds = []
    while s < e:
        nxt = min(s + pd.DateOffset(months=months), e)
        folds.append(Fold(s, nxt, s - pd.Timedelta(days=embargo_days)))
        s = nxt
    return folds


def in_train(t0: pd.Series, fold: Fold) -> pd.Series:
    """Purge + embargo: the 60-minute window must have ended by ``fold.train_end``."""
    return (t0 + 60 * MIN) <= fold.train_end


# ------------------------------------------------------------------------------- build


def build(
    minutes: pd.DataFrame, calendar: pd.DataFrame, start: str, end: str, importance: int = 3
) -> tuple[pd.DataFrame, dict]:
    """Clusters in [start, end) with gates, targets and stage A/B/C inputs. Returns the frame and
    a counts summary (§8.6: every exclusion counted per year)."""
    s, e = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    check_names(calendar, importance)
    sparse = set(sparse_days(minutes))
    minutes = minutes.loc[~minutes.index.floor("D").isin(sparse)]
    rows = clusters(calendar, importance)
    rows = rows[(rows.t0 >= s) & (rows.t0 < e)].reset_index(drop=True)
    gates = pd.DataFrame([g3(minutes, t) for t in rows.t0])
    tg = pd.DataFrame([targets(minutes, t) for t in rows.t0])
    sc = pd.DataFrame([stage_c(minutes, t) for t in rows.t0])
    frame = pd.concat([rows, gates, tg, sc], axis=1)
    frame.loc[frame.overlap_60, ["y60", "y60_close", "y_e4"]] = np.nan
    history = frame.loc[frame.ok, ["lead", "t0", "y60"]]
    a = stage_a(minutes, rows, history).drop(columns=["lead", "n_releases", "n_high", "fomc"])
    b = stage_b(rows, surprise_z(calendar))
    frame = frame.merge(a.drop(columns=["fomc_sep", "non_usd"]), on="t0").merge(b, on="t0")
    year = frame.t0.dt.year
    counts = {
        "clusters": frame.groupby(year).size().to_dict(),
        "g3_excluded": (~frame.ok).groupby(year).sum().to_dict(),
        "g3_excluded_original_rule": (~frame.ok_original).groupby(year).sum().to_dict(),
        "overlap_60_dropped": frame.overlap_60.groupby(year).sum().to_dict(),
        "no_z": frame.z_missing.groupby(year).sum().to_dict(),
        "sparse_days_dropped": len(sparse),
    }
    return frame, counts


def count(
    minutes: pd.DataFrame, calendar: pd.DataFrame, start: str, end: str, importance: int = 3
) -> dict:
    """Clusters in [start, end) and how many pass G3, from the calendar and bar timestamps only.
    No price, target or feature is computed, so it may run on periods not yet read (the E1
    power statement under Option 1)."""
    s, e = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    check_names(calendar, importance)
    stamps = pd.DataFrame(index=minutes.index)  # bar presence only
    sparse = set(sparse_days(stamps))
    stamps = stamps.loc[~stamps.index.floor("D").isin(sparse)]
    rows = clusters(calendar, importance)
    rows = rows[(rows.t0 >= s) & (rows.t0 < e)].reset_index(drop=True)
    ok = pd.Series([g3(stamps, t)["ok"] for t in rows.t0], dtype=bool)
    usable = ok & ~rows.overlap_60.astype(bool)
    year = rows.t0.dt.year
    blocks = rows.t0.dt.floor("D").sub(s).dt.days // 28
    return {
        "clusters": rows.groupby(year).size().to_dict(),
        "pass_g3": ok.groupby(year).sum().to_dict(),
        "usable_y60": int(usable.sum()),
        "four_week_blocks_with_a_cluster": int(blocks[usable].nunique()),
        "mean_clusters_per_block": float(usable.sum() / max(blocks[usable].nunique(), 1)),
        "sparse_days_dropped": len(sparse),
    }


def main(argv: list[str]) -> int:
    if argv[:1] == ["power"]:  # stage A models and the E1 power statement (development only)
        from app.research import news_models

        return news_models.main(argv[1:])
    if argv[:1] == ["run"]:  # the registered run (PREREG_NEWS_REVISED, approved at a9df605)
        from app.research import news_run

        return news_run.main(argv[1:])
    if argv[:1] == ["final"]:  # the 2026 cTrader final test (PREREG_E7_FINAL.md)
        from app.research import news_final

        return news_final.main(argv[1:])
    ap = argparse.ArgumentParser(prog="python -m app research news-impact", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="clusters, gates, targets, stage inputs (no model)")
    b.add_argument("--calendar", type=Path, required=True, help="calendar.parquet")
    b.add_argument("--minutes", type=Path, required=True, help="UTC M1 bars parquet")
    b.add_argument("--start", default="2012-01-01")
    b.add_argument("--end", default="2018-01-01", help="exclusive; default = development only")
    b.add_argument("--out", type=Path, default=Path("data/processed/news-impact/clusters.parquet"))
    c = sub.add_parser("count", help="cluster and G3 counts only: no prices, targets or models")
    c.add_argument("--calendar", type=Path, required=True, help="calendar.parquet")
    c.add_argument("--minutes", type=Path, required=True, help="UTC M1 bars parquet")
    c.add_argument("--start", required=True)
    c.add_argument("--end", required=True, help="exclusive")
    args = ap.parse_args(argv)
    end = pd.Timestamp(args.end, tz="UTC")
    if args.cmd == "count":
        calendar = pd.read_parquet(args.calendar)
        calendar = calendar[calendar.ts_utc < end + pd.Timedelta(days=1)]
        stamps = pd.read_parquet(
            args.minutes,
            columns=["ts_utc"],
            filters=[("ts_utc", "<", end + pd.Timedelta(hours=2))],
        )
        stamps = stamps.set_index("ts_utc").sort_index()
        print(json.dumps(count(stamps, calendar, args.start, args.end), indent=2, default=str))
        return 0
    calendar = pd.read_parquet(args.calendar)
    calendar = calendar[calendar.ts_utc < end + pd.Timedelta(days=1)]
    minutes = pd.read_parquet(args.minutes, filters=[("ts_utc", "<", end + pd.Timedelta(hours=2))])
    minutes = minutes.set_index("ts_utc").sort_index()
    frame, counts = build(minutes, calendar, args.start, args.end)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(args.out, index=False)
    print(json.dumps(counts, indent=2, default=str))
    return 0
