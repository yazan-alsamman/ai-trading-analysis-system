"""Cost regime (docs/vol/COST_REGIME.md): hand-built 15m bars with a known ATR and spread."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.scoring import cost_regime as cr

COMMISSION = 0.07


def bars(days: int = 35, half_range: float = 1.0, spread: float = 0.05,
         start: str = "2026-03-02 00:00") -> pd.DataFrame:  # fmt: skip
    ts = pd.date_range(start, periods=days * 96, freq="15min", tz="UTC")
    p = np.full(len(ts), 2000.0)
    return pd.DataFrame({"ts_utc": ts, "open": p, "high": p + half_range, "low": p - half_range,
                         "close": p, "spread": np.full(len(ts), spread)})  # fmt: skip


def at(m: pd.DataFrame) -> pd.Timestamp:
    return pd.Timestamp(m["ts_utc"].iloc[-1]) + pd.Timedelta(minutes=15)


def test_known_value_high_cost():
    m = bars(half_range=1.0, spread=0.05)  # ATR 2, cost 0.12 -> 0.06
    r = cr.regime(m, at(m), COMMISSION)
    assert r.status == "ok" and r.days == 20
    assert r.cost_atr == 0.06 and r.state == "high_cost"
    assert r.atr_1h_usd == 2.0 and r.cost_usd == 0.12


def test_known_value_low_cost():
    m = bars(half_range=3.0, spread=0.05)  # ATR 6, cost 0.12 -> 0.02
    r = cr.regime(m, at(m), COMMISSION)
    assert r.cost_atr == 0.02 and r.state == "low_cost"


def test_threshold_is_inclusive():
    m = bars(half_range=2.0, spread=0.05)  # ATR 4, 0.12 / 4 = 0.03
    assert cr.regime(m, at(m), COMMISSION).state == "low_cost"


def test_no_look_ahead():
    m = bars(days=40)
    m.loc[m.index >= 35 * 96, ["high", "low", "spread"]] = [2100.0, 1900.0, 5.0]
    cut = pd.Timestamp(m["ts_utc"].iloc[35 * 96 - 1]) + pd.Timedelta(minutes=15)
    full = cr.regime(m, cut, COMMISSION)
    part = cr.regime(m.iloc[: 35 * 96], cut, COMMISSION)
    assert full == part and full.status == "ok"


def test_short_history_and_missing_spread_and_unsupported():
    m = bars(days=15)
    assert cr.regime(m, at(m), COMMISSION).status == "insufficient_history"
    m = bars()
    m.loc[m.index >= len(m) - 3 * 96, "spread"] = np.nan
    assert cr.regime(m, at(m), COMMISSION).status == "missing_spread"
    assert cr.regime(bars(), at(bars()), None).status == "not_supported"


def test_today_is_left_out():
    m = bars()
    base = cr.regime(m, at(m), COMMISSION)
    # make today's bars (after the last New York midnight) costly: nothing changes
    ny = pd.DatetimeIndex(m["ts_utc"]).tz_convert(cr.NY)
    today = ny[-1].normalize()
    m.loc[np.asarray(ny >= today), "spread"] = 9.0
    assert cr.regime(m, at(m), COMMISSION) == base
