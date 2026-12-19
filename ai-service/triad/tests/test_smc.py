import numpy as np
import pandas as pd

from tsr.smc import resample, structure_events, sweep_events, swings


def synth(n=20000, seed=5):
    idx = pd.date_range("2024-03-04 00:00", periods=n, freq="1min", tz="UTC")
    rng = np.random.default_rng(seed)
    c = 2000 + np.cumsum(rng.normal(0, 0.4, n))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + rng.uniform(0, 0.3, n),
                         "low": np.minimum(o, c) - rng.uniform(0, 0.3, n), "close": c}, index=idx)


def test_swing_known_only_after_n_bars():
    tf = resample(synth(), "5min")
    sw = swings(tf, 3)
    assert (sw.known_at == sw.s + 3).all()
    h = tf.high.to_numpy()
    s = sw[sw.kind == "H"].s.to_numpy()
    assert all(h[x] > h[x - 3:x].max() and h[x] > h[x + 1:x + 4].max() for x in s[:50])


def _same_until(a: pd.DataFrame, b: pd.DataFrame, cut: int):
    pd.testing.assert_frame_equal(a[a.t <= cut].reset_index(drop=True), b[b.t <= cut].reset_index(drop=True))


def test_structure_and_sweeps_ignore_future():
    bars = synth()
    tf_a = resample(bars, "5min")
    b2 = bars.copy()
    cut_time = bars.index[len(bars) // 2]
    m = b2.index > cut_time
    b2.loc[m, ["open", "high", "low", "close"]] += np.linspace(0, 80, m.sum())[:, None]
    tf_b = resample(b2, "5min")
    cut = int(pd.DatetimeIndex(tf_a.close_time).searchsorted(cut_time, side="right")) - 1
    for mode in ("close", "wick"):
        _same_until(structure_events(tf_a, 3, mode), structure_events(tf_b, 3, mode), cut)
    for reclaim in (0, 3):
        ea = sweep_events(tf_a, 3, reclaim=reclaim).reset_index(drop=True)
        eb = sweep_events(tf_b, 3, reclaim=reclaim).reset_index(drop=True)
        _same_until(ea, eb, cut)
        assert len(ea) > 0


def test_ict_sequence_ignores_future():
    from tsr.ict import sequence
    bars = synth(seed=11)
    b2 = bars.copy()
    cut_time = bars.index[len(bars) // 2]
    m = b2.index > cut_time
    b2.loc[m, ["open", "high", "low", "close"]] -= np.linspace(0, 60, m.sum())[:, None]
    tf_a, tf_b = resample(bars, "5min"), resample(b2, "5min")
    cut = int(pd.DatetimeIndex(tf_a.close_time).searchsorted(cut_time, side="right")) - 1
    sa = sequence(tf_a, sweep_events(tf_a, 2), n=2, window=12)
    sb = sequence(tf_b, sweep_events(tf_b, 2), n=2, window=12)
    pd.testing.assert_frame_equal(sa[sa.t_choch <= cut].reset_index(drop=True),
                                  sb[sb.t_choch <= cut].reset_index(drop=True))
    assert len(sa) > 0
    assert (sa.t_choch > sa.t_sweep).all()
    assert np.all(np.where(sa.side > 0, sa.fvg_top > sa.fvg_bot, sa.fvg_top > sa.fvg_bot))


def test_bos_choch_labels_follow_trend():
    tf = resample(synth(), "5min")
    ev = structure_events(tf, 2, "close")
    trend = 0
    for r in ev.itertuples():
        expected = "BOS" if trend in (0, r.side) else "CHoCH"
        assert r.kind == expected
        trend = r.side
