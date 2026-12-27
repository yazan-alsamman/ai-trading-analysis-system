"""Chart snapshot (src/tsr/live/chart.py) on synthetic bars: levels, statuses and structure, no models needed."""
import json

import numpy as np
import pandas as pd

from tsr.live import chart as CH


def _bars(days=40, seed=0):
    idx = pd.date_range("2025-03-02 23:00", periods=days * 1440, freq="1min", tz="UTC")
    ny = idx.tz_convert("America/New_York")
    idx = idx[~((ny.dayofweek == 5) | ((ny.dayofweek == 4) & (ny.hour >= 17)) | ((ny.dayofweek == 6) & (ny.hour < 18)))]
    rng = np.random.default_rng(seed)
    c = 3000 + np.cumsum(rng.normal(0, 0.4, len(idx)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.3, len(idx)); l = np.minimum(o, c) - rng.uniform(0, 0.3, len(idx))
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": rng.integers(20, 200, len(idx)),
                         "volume": 0, "spread": 20}, index=idx)


def test_snapshot_without_models():
    B = _bars()
    B = B[B.index <= B.index[-1] - pd.Timedelta(hours=10)]
    cal = pd.DataFrame({"ts": pd.to_datetime(["2025-04-10 12:30"], utc=True), "currency": ["USD"], "importance": [3],
                        "event": ["CPI"], "value_id": [1]})
    s = CH.snapshot(B, cal)
    assert s["schema"] == CH.SCHEMA and s["label"] == "demo / forward test"
    c = s["context"]
    d = [abs(x["distance_usd"]) for x in c["levels"]]
    assert d == sorted(d) and all((x["where"] == "above") == (x["distance_usd"] > 0) for x in c["levels"])
    assert len(s["scenarios"]) <= 8
    for sc in s["scenarios"]:
        assert (sc["side"] == "buy") == (sc["level_price"] > c["price"])
        assert sc["status"]
        assert "levels" not in sc and "trend" not in sc            # no models given
    json.dumps(s)
