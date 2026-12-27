import numpy as np
import pandas as pd

from tsr.features import context_arrays, event_features
from tsr.levels import build_levels


def synth(days=12, seed=1):
    idx = pd.date_range("2024-03-04 23:00", periods=days * 1440, freq="1min", tz="UTC")
    idx = idx[idx.tz_convert("America/New_York").hour != 17]
    rng = np.random.default_rng(seed)
    c = 2000 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + 0.1, "low": np.minimum(o, c) - 0.1, "close": c,
                         "tick_volume": rng.integers(10, 100, len(idx)), "spread": 0.2}, index=idx)


def test_event_features_ignore_future_bars():
    a = synth()
    b = a.copy()
    cut_pos = len(a) * 2 // 3
    cut = a.index[cut_pos]
    fut = b.index > cut
    b.loc[fut, ["open", "high", "low", "close"]] *= 1.05
    b.loc[fut, "tick_volume"] *= 3
    i = np.arange(7000, cut_pos + 1, 37)  # events at or before the cut, after indicator warm-up
    side = np.where(i % 2 == 0, 1, -1)
    feats = []
    for df in (a, b):
        arr = context_arrays(df, build_levels(df))
        feats.append(event_features(arr, i, side, df["close"].to_numpy()[i] - side * 0.5,
                                    np.zeros(len(i), int), np.zeros(len(i), int)))
    pd.testing.assert_frame_equal(feats[0], feats[1])
    assert feats[0].notna().mean().min() > 0.5  # features are actually populated
