"""Leakage and integrity tests for the data layer (synthetic data; no market files needed)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from gold_ai import periods, registry
from gold_ai.data.bars import asof, build_tf, server_to_utc


@pytest.fixture(autouse=True)
def _tmp_registry(tmp_path, monkeypatch):
    """Keep test runs out of the real audit trail."""
    monkeypatch.setattr(registry, "REGISTRY", tmp_path)
    yield


def synth_m1(start_srv="2025-03-24 01:00", days=3, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    srv = pd.DatetimeIndex([])
    for d in range(days):
        day = pd.Timestamp(start_srv) + pd.Timedelta(days=d)
        srv = srv.append(pd.date_range(day, day + pd.Timedelta(hours=22, minutes=58), freq="1min"))
    srv = srv[srv.dayofweek < 5]
    c = 3000 + rng.normal(0, 0.5, len(srv)).cumsum()
    o = np.r_[c[0], c[:-1]]
    m = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 0.1, "low": np.minimum(o, c) - 0.1, "close": c,
                      "tick_volume": 100, "spread_f": 15.0}, index=server_to_utc(srv))
    m["srv"] = srv
    return m


def test_server_to_utc_dst():
    # winter UTC+2, summer UTC+3 (EU rules)
    assert server_to_utc(pd.DatetimeIndex(["2025-01-15 10:00"]))[0] == pd.Timestamp("2025-01-15 08:00", tz="UTC")
    assert server_to_utc(pd.DatetimeIndex(["2025-07-15 10:00"]))[0] == pd.Timestamp("2025-07-15 07:00", tz="UTC")
    with pytest.raises(Exception):
        server_to_utc(pd.DatetimeIndex(["2025-10-26 03:30"]))   # ambiguous: clock goes back
    with pytest.raises(Exception):
        server_to_utc(pd.DatetimeIndex(["2025-03-30 03:30"]))   # does not exist: clock goes forward


@pytest.mark.parametrize("tf", ["M5", "M15", "H1", "H4", "D1"])
def test_asof_never_uses_incomplete_bar(tf):
    m = synth_m1()
    b = build_tf(m, tf)
    dec = m.index + pd.Timedelta(minutes=1)              # decision time = M1 close
    a = asof(dec, b, ["close"], prefix="x_")
    used_open = pd.DatetimeIndex(a["x_bar_open_utc"].dropna())
    used_avail = b.loc[used_open, "avail_utc"].to_numpy()
    assert (used_avail <= dec[a["x_bar_open_utc"].notna().to_numpy()].to_numpy()).all()
    # and it is the latest such bar
    nxt = np.searchsorted(b["avail_utc"].to_numpy(), dec.to_numpy(), side="right")
    has_next = nxt < len(b)
    assert (b["avail_utc"].to_numpy()[nxt[has_next]] > dec.to_numpy()[has_next]).all()


@pytest.mark.parametrize("tf", ["M5", "H1", "H4", "D1"])
def test_truncation_invariance(tf):
    """Bars complete before a cut are identical whether built from truncated or full data."""
    m = synth_m1(days=4)
    cut = m.index[len(m) // 2] + pd.Timedelta(minutes=1)
    full = build_tf(m, tf)
    trunc = build_tf(m[m.index < cut], tf)
    done = trunc[trunc["avail_utc"] <= cut]
    pd.testing.assert_frame_equal(done, full.loc[done.index])


def test_asof_features_truncation_invariance():
    m = synth_m1(days=4)
    cut = m.index[len(m) // 2] + pd.Timedelta(minutes=1)
    dec = m.index[m.index < cut] + pd.Timedelta(minutes=1)
    for tf in ["M15", "H1", "D1"]:
        a_full = asof(dec, build_tf(m, tf), ["open", "high", "low", "close"])
        a_trunc = asof(dec, build_tf(m[m.index < cut], tf), ["open", "high", "low", "close"])
        pd.testing.assert_frame_equal(a_full, a_trunc)


def test_truncation_check_catches_a_planted_leak():
    """Sensitivity check: joining on bar open (not completion) must break truncation invariance."""
    m = synth_m1(days=4)
    cut = m.index[len(m) // 2] + pd.Timedelta(minutes=7)
    dec = m.index[m.index < cut] + pd.Timedelta(minutes=1)

    def leaky(bars):
        b = bars.copy()
        b["avail_utc"] = b.index          # pretends a bar is known when it opens
        return asof(dec, b, ["close"])

    full, trunc = leaky(build_tf(m, "H1")), leaky(build_tf(m[m.index < cut], "H1"))
    assert not full["close"].equals(trunc["close"])


def test_guard_blocks_locked_periods():
    idx = pd.date_range("2025-06-25", "2025-07-05", freq="1h", tz="UTC")
    df = pd.DataFrame({"x": 1}, index=idx)
    out = periods.guard(df)
    assert out.index.max() < periods.bounds("VAL")[1]
    with pytest.raises(PermissionError):
        periods.guard(df, through="SEMI_HOLDOUT")
    with pytest.raises(PermissionError):
        periods.guard(df, through="SEMI_HOLDOUT", key="wrong")
    with pytest.raises(PermissionError):
        periods.guard(df, through="ALL")
    assert len(periods.guard(df, through="SEMI_HOLDOUT", key="OPEN-SEMI-HOLDOUT", purpose="test")) == len(df)


def test_periods_config_is_frozen():
    registry.verify(periods.CONFIG / "periods.yaml")


def test_freeze_roundtrip(tmp_path):
    f = tmp_path / "plan.md"
    f.write_text("rules", encoding="utf-8")
    registry.freeze(f)
    registry.verify(f)
    with pytest.raises(FileExistsError):
        registry.freeze(f)
    f.write_text("rules changed", encoding="utf-8")
    with pytest.raises(RuntimeError):
        registry.verify(f)
