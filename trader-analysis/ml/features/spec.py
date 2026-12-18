"""The feature dictionary: every model input, its group, timeframe level, definition and
effective look-back. This is the ONLY list of columns a model may read (the allow-list).

The look-back is the effective one, in TRADING minutes: bars x the timeframe's length. For an
EMA or an ATR it is 3 x its period in bars (an older bar weighs under 5 %), for a window of n bars
it is n. A feature is NaN if any bar of its look-back is defective (a gap), whatever its value
would be. The values of rule C01 are computed over the app's ``warmup_bars`` = 200 closed bars,
whose older bars only seed the EMA and the ATR. ``python -m ml.features.spec`` prints the
dictionary and the embargo it implies; ``docs/features.md`` is that output.
"""

from dataclasses import dataclass

from ml.config import ModelConfig, load_model_config

MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240}
DIRECTION, HORIZON = "direction", "horizon"
KEYS = ("t", HORIZON, DIRECTION)  # a row's key; the feature table also carries these
SESSION_NAMES = ("off", "asia", "london", "new_york")  # the codes 0-3 of ``session``


@dataclass(frozen=True)
class Feature:
    name: str
    group: str
    level: int | None  # 0, 1, 2 = tf0, tf1, tf2; None: not tied to a timeframe
    directional: bool  # multiplied by the trade direction
    definition: str
    kind: str  # "float", "int" or "category"
    bars: int | None  # effective look-back in bars of the level's timeframe, if it has one
    window: str  # else what it is: "session", "week", "calendar" or "none"


def feature_defs(config: ModelConfig) -> list[Feature]:
    f, ctx = config.features, config.context
    out: list[Feature] = []

    def add(name, group, level, directional, definition, kind="float", window="none", bars=None):
        out.append(Feature(name, group, level, directional, definition, kind, bars, window))

    k_ema = 3 * ctx["ema_period"]  # an older bar weighs under 5 % in the EMA
    k_atr = 3 * ctx["atr_period"]
    for k in (0, 1, 2):
        t = f"tf{k}_"
        add(t + "ema_dist", "trend", k, True,
            f"(close - EMA{ctx['ema_period']}) / ATR{ctx['atr_period']} of the last closed tf{k} "
            f"bar, rule C01 (over the last {ctx['warmup_bars']} closed bars)", bars=k_ema)  # fmt: skip
        add(t + "ema_slope", "trend", k, True,
            f"(EMA now - EMA {ctx['slope_bars']} bars earlier) / ATR, rule C01", bars=k_ema)  # fmt: skip
        add(t + "trend_state", "trend", k, True,
            f"rule C01's three-state trend: +1 up, 0 neutral, -1 down (slope_min "
            f"{ctx['slope_min']} ATR)", bars=k_ema)  # fmt: skip
        for n in f["ret_bars"]:
            add(t + f"ret_{n}", "trend", k, True,
                f"(close of the last closed tf{k} bar - the close {n} bars earlier) / ATR",
                bars=max(k_atr, n))  # fmt: skip
        for n in f["range_bars"]:
            add(t + f"range_pos_{n}", "trend", k, False,
                f"(close - lowest low) / (highest high - lowest low) of the last {n} closed "
                f"tf{k} bars: 0 at the bottom, 1 at the top", bars=n)  # fmt: skip
        n = f["swing_bars"]
        add(t + "swing_high_dist", "trend", k, True,
            f"(highest high of the last {n} closed tf{k} bars - close) / ATR",
            bars=max(k_atr, n))  # fmt: skip
        add(t + "swing_low_dist", "trend", k, True,
            f"(close - lowest low of the last {n} closed tf{k} bars) / ATR",
            bars=max(k_atr, n))  # fmt: skip
    for k in (0, 1, 2):
        add(f"tf{k}_atr_pctile", "volatility", k, False,
            f"percentile (0-1) of ATR{ctx['atr_period']} of tf{k} (rule C01) in percent of the "
            f"last close within the same value sampled at every H1 close over the previous "
            f"{f['atr_regime_days']} trading days (samples strictly before t)",
            window="regime", bars=None)  # fmt: skip
    p = f["atr_long_period"]
    add("tf0_atr_ratio", "volatility", 0, False,
        f"ATR{ctx['atr_period']} / ATR{p} on tf0 (ATR{p} over the last "
        f"{p * f['atr_window_multiple']} closed bars)", bars=p * f["atr_window_multiple"])  # fmt: skip
    add("session_range_ratio", "volatility", None, False,
        f"range of the running session so far (M1 highs/lows from its open) / the median full "
        f"range of the same session over the previous {f['typical_session_days']} trading days "
        f"(at least {f['typical_min_days']} usable)", window="session")  # fmt: skip
    n = f["extension_bars"]
    add("tf0_ext_sma", "extension", 0, True,
        f"(close - mean of the last {n} closes) / ATR on tf0", bars=max(k_atr, n))  # fmt: skip
    add("tf0_consec_candles", "extension", 0, True,
        f"consecutive candles of the same colour ending at the last closed tf0 bar: positive "
        f"for up candles, negative for down, capped at {f['consecutive_cap']}",
        bars=f["consecutive_cap"])  # fmt: skip
    add("session", "session_calendar", None, False,
        "the most recently opened running session: 0 off, 1 asia, 2 london, 3 new_york "
        "(sessions in their own IANA zones, config [sessions])", "category", "none")  # fmt: skip
    add("min_since_session_open", "session_calendar", None, False,
        "minutes since that session's open (empty when no session runs)", "int", "none")  # fmt: skip
    add("dow_ny", "session_calendar", None, False,
        "day of the week in New York, Monday 0 ... Sunday 6", "category", "none")  # fmt: skip
    add("min_since_week_open", "session_calendar", None, False,
        "trading minutes since the weekly open (the reopening after the weekend closure)",
        "int", "week")  # fmt: skip
    cap = f["calendar_cap_minutes"]
    for kind in ("high", "medium"):
        add(f"min_to_{kind}_event", "session_calendar", None, False,
            f"minutes until the next {kind.capitalize()} event known at t "
            f"(Calendar.known_at), capped at {cap}", "int", "calendar")  # fmt: skip
        add(f"min_since_{kind}_event", "session_calendar", None, False,
            f"minutes since the last {kind.capitalize()} event known at t, capped at {cap}",
            "int", "calendar")  # fmt: skip
    add(DIRECTION, "setup", None, True, "+1 long, -1 short", "int", "none")
    add(HORIZON, "setup", None, False, "H-scalp, H-short or H-intraday", "category", "none")
    return out


def feature_names(config: ModelConfig) -> list[str]:
    return [d.name for d in feature_defs(config)]


def levels(config: ModelConfig, horizon: str) -> list[str]:
    """The absolute timeframes of tf0, tf1, tf2 for a horizon."""
    found = config.features["levels"][horizon]
    if found[0] != config.horizons[horizon].timeframe:
        raise ValueError(f"tf0 of {horizon} must be its own timeframe")
    return found


def lookback_minutes(d: Feature, horizon: str, config: ModelConfig) -> int:
    """Effective look-back of a feature for a horizon, in trading minutes."""
    f = config.features
    day = f["trading_hours_per_week"] * 60 // 5  # trading minutes per day
    if d.bars is not None:
        return d.bars * MINUTES[levels(config, horizon)[d.level]]
    if d.window == "regime":  # the samples' window + rule C01's bars of the slowest timeframe
        slowest = max(MINUTES[levels(config, horizon)[d.level]], 1)
        return f["atr_regime_days"] * day + config.context["warmup_bars"] * slowest
    if d.window == "session":
        return (f["typical_session_days"] + 1) * day
    if d.window == "week":
        return f["trading_hours_per_week"] * 60
    if d.window == "calendar":
        return f["calendar_cap_minutes"]
    return 0


def longest_lookback_minutes(config: ModelConfig) -> int:
    return max(
        lookback_minutes(d, h, config) for d in feature_defs(config) for h in config.horizons
    )


def calendar_hours(trading_minutes: int, config: ModelConfig) -> float:
    """Calendar hours a span of trading minutes can cover: the gold week has
    ``trading_hours_per_week`` trading hours in 168."""
    return trading_minutes / 60 * 168 / config.features["trading_hours_per_week"]


def embargo_hours(config: ModelConfig) -> float:
    return config.embargo.total_seconds() / 3600


GROUPS = {
    "trend": "Trend and structure",
    "volatility": "Volatility",
    "extension": "Extension",
    "session_calendar": "Session and calendar",
    "setup": "Setup",
}


def render_dictionary(config: ModelConfig) -> str:
    """The feature dictionary as markdown (committed as docs/features.md; no data in it)."""
    lines = [
        "# Feature dictionary (milestone 2, step 4)",
        "",
        "Generated by `python -m ml.features.spec` from `config/model_v1.toml`; checked by "
        "`tests/test_features_dictionary.py`. No data in this file.",
        "",
        "`tf0/tf1/tf2` are relative timeframe levels, so one model serves every horizon:",
        "",
        "| Horizon | tf0 | tf1 | tf2 |",
        "|---|---|---|---|",
    ]
    for h in config.horizons:
        lines.append(f"| {h} | " + " | ".join(levels(config, h)) + " |")
    lines += [
        "",
        "Directional features are multiplied by the trade direction (+1 long, -1 short): they "
        'read "with" (positive) or "against" (negative) the trade. Look-backs are trading '
        "minutes for (H-scalp / H-short / H-intraday).",
        "",
    ]
    for key, title in GROUPS.items():
        rows = [d for d in feature_defs(config) if d.group == key]
        lines += [f"## {title} ({len(rows)})", "", "| Feature | Level | Signed | Definition | Look-back |",
                  "|---|---|---|---|---|"]  # fmt: skip
        for d in rows:
            lb = " / ".join(f"{lookback_minutes(d, h, config):,}" for h in config.horizons)
            lvl = "-" if d.level is None else f"tf{d.level}"
            signed = "yes" if d.directional else "no"
            lines.append(f"| `{d.name}` | {lvl} | {signed} | {d.definition} | {lb} |")
        lines.append("")
    lines += [
        "## Embargo",
        "",
        f"Longest effective look-back: {longest_lookback_minutes(config):,} trading minutes (the "
        f"{config.features['atr_regime_days']}-day regime window). It is NOT part of the embargo: "
        "the splits are strictly forward in time, and a feature that reads older bars from an "
        "earlier period uses past data, as a deployed model does. Leakage across a boundary comes "
        "from label windows, which purging removes. The embargo (trading time, both sides of "
        f"validation) is the longest label window including the daily break (9 h) + one trading "
        f"week (115 h) = {embargo_hours(config):g} trading hours (`config/model_v1.toml`).",
        "",
        "## Missing values",
        "",
        f"A feature is NaN only if (a) fewer than {config.features['min_present_share']:.0%} of "
        "the expected open-market bars of its look-back are present, or (b) any of the last "
        f"{config.features['recent_bars']} bars before t on its timeframe is missing. Otherwise "
        "missing bars are skipped, as `app/` aggregates bars. Holiday closures and early closes "
        "(`config/model_holidays.toml`) are closed market, like weekends.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(render_dictionary(load_model_config()))
