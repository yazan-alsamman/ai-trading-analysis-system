import numpy as np

from level_story import NAMES, day_first_index, story_features


def mk(c, spread=0.2):
    c = np.asarray(c, float)
    return c + spread, c - spread, c


def run(c, i, side, L, A=1.0, days=None, lv=None, spread=0.2):
    h, l, c = mk(c, spread)
    n = len(c)
    dfi = day_first_index(np.zeros(n, int) if days is None else np.asarray(days))
    lv = np.full((n, 1), np.nan) if lv is None else lv
    out = story_features(h, l, c, np.full(n, A), dfi, lv, np.array([i]), np.array([side]), np.array([L]))
    return dict(zip(NAMES, out[0]))


def test_touches_and_dwell():
    # level 10; price comes up to 9.95 (high 10.15 reaches it) twice, closes below, then breaks at bar 9
    c = [9.0, 9.5, 9.95, 9.6, 9.3, 9.95, 9.72, 9.8, 9.9, 10.3]
    f = run(c, 9, +1, 10.0)
    # bars with high >= 9.9 and close <= 10: closes 9.95, 9.95, 9.72(h 9.92), 9.8, 9.9 -> 5
    assert f["touch240"] == 5 and f["touch_day"] == 5
    # |close - 10| <= 0.25: 9.95, 9.95, 9.8, 9.9 -> 4
    assert f["dwell60"] == 4


def test_held_and_cross():
    c = [10.5, 10.2, 9.8, 9.5, 9.7, 10.1, 9.9, 9.6, 10.4]
    f = run(c, 8, +1, 10.0)
    # last close above 10 before bar 8 is bar 5 -> held = 3
    assert np.isclose(f["held"], np.log1p(3))
    # sign changes of close-10 over bars 0..7: 10.2->9.8, 9.7->10.1, 10.1->9.9 -> 3
    assert f["cross_day"] == 3


def test_day_start_resets_counts():
    c = [9.95, 9.95, 9.95, 9.0, 9.2, 10.3]
    f = run(c, 5, +1, 10.0, days=[0, 0, 0, 1, 1, 1])
    assert f["touch240"] == 3 and f["touch_day"] == 0 and f["cross_day"] == 0


def test_ranges_and_room_behind():
    c = np.r_[np.full(100, 9.0), np.linspace(9, 9.9, 30), 10.3]
    lv = np.full((len(c), 2), np.nan)
    lv[:, 0] = 10.0          # the broken level itself (excluded)
    lv[:, 1] = 9.5           # level behind a buy at 10.3 -> 0.8 A
    f = run(c, len(c) - 1, +1, 10.0, A=2.0, lv=lv)
    assert np.isclose(f["rng30"], ((9.9 + 0.2) - (9.0 - 0.2)) / 2.0, atol=0.02)
    assert np.isclose(f["room_behind"], 0.4)


def test_no_lookahead():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 0.3, 600))
    a = run(c, 400, -1, c[400] + 0.5)
    c2 = c.copy()
    c2[401:] += 50
    b = run(c2, 400, -1, c[400] + 0.5)
    assert a == b


def test_sell_side_symmetry():
    c = np.array([9.0, 9.5, 9.95, 9.6, 9.3, 9.95, 9.7, 9.8, 9.9, 10.3])
    up = run(c, 9, +1, 10.0)
    dn = run(20 - c, 9, -1, 10.0)
    for k in NAMES:
        assert np.isclose(up[k], dn[k], equal_nan=True), k
