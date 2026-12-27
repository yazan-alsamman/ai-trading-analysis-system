import numpy as np
import pandas as pd

from tsr.setups_extra import news_events, orb_events


def synth(days=6, seed=3):
    idx = pd.date_range("2024-03-04 23:00", periods=days * 1440, freq="1min", tz="UTC")
    idx = idx[idx.tz_convert("America/New_York").hour != 17]
    rng = np.random.default_rng(seed)
    c = 2000 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + 0.1, "low": np.minimum(o, c) - 0.1,
                         "close": c, "tick_volume": 50, "spread": 0.2}, index=idx)


def _perturb_after(df, cut):
    b = df.copy()
    m = b.index > cut
    b.loc[m, ["open", "high", "low", "close"]] += 40
    return b


def test_orb_events_ignore_future():
    a = synth()
    cut = a.index[len(a) // 2]
    ea, eb = orb_events(a, "NY", 15), orb_events(_perturb_after(a, cut), "NY", 15)
    cut_i = a.index.get_loc(cut)
    pd.testing.assert_frame_equal(ea[ea.i <= cut_i].reset_index(drop=True), eb[eb.i <= cut_i].reset_index(drop=True))
    assert len(ea) > 0


def test_orb_signal_after_window_and_beyond_range():
    a = synth()
    ev = orb_events(a, "LDN", 30)
    loc = a.index[ev.i].tz_convert("Europe/London")
    assert ((loc.hour * 60 + loc.minute) >= 8 * 60 + 30).all()
    c = a.close.to_numpy()[ev.i]
    assert np.all(np.where(ev.kind == "break_up", c > ev.level, c < ev.level))


def test_news_events_decide_after_wait():
    a = synth()
    t = a.index[3000]
    cal = pd.DataFrame({"ts": [t], "currency": "USD", "importance": 3, "impact": 1, "event": "NFP", "event_id": 1})
    ev = news_events(a, cal, wait=15)
    assert a.index[ev.i[0]] == t + pd.Timedelta(minutes=14)          # bar closing at T+15
    assert ev.level[0] == a.close.iloc[2999]                          # last close before the release
    ev_b = news_events(_perturb_after(a, t + pd.Timedelta(minutes=14)), cal, wait=15)
    pd.testing.assert_frame_equal(ev, ev_b)
