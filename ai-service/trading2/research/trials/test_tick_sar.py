import numpy as np

from tick_sar import pnl, sar


def mk(mid, spread=0.1):
    mid = np.asarray(mid, float)
    return mid - spread / 2, mid + spread / 2


def test_entry_long_and_reverse():
    # up 2, then down 3: enter long at +1 (ask >= ask0+1), reverse when bid <= max_bid - 1
    bid, ask = mk([100, 100.5, 101, 101.5, 102, 101.5, 101, 100.5, 100])
    tr = sar(bid, ask, 1.0)
    assert tr[0][0] == 1 and tr[0][1] == 2            # ask 101.05 >= 100.05 + 1
    assert tr[0][2] == 6                               # bid 100.95 <= 101.95 - 1
    assert tr[1][0] == -1 and tr[1][1] == 6            # reversed into a short on the same tick
    assert np.isclose(tr[0][4], bid[6]) and np.isclose(tr[1][3], bid[6])


def test_short_exit_uses_ask_and_session_close():
    bid, ask = mk([100, 99.5, 99, 98, 97, 97.5, 98.2, 98.4])
    tr = sar(bid, ask, 1.0)
    assert tr[0][0] == -1 and tr[0][1] == 2            # bid 98.95 <= 99.95 - 1
    # lowest ask 97.05; reverse when ask >= 98.05 -> index 6 (ask 98.25)
    assert tr[0][2] == 6 and np.isclose(tr[0][4], ask[6])
    assert tr[-1][2] == len(bid) - 1                   # last leg closed at session end


def test_no_trade_when_flat():
    bid, ask = mk([100, 100.2, 99.9, 100.1])
    assert sar(bid, ask, 1.0) == []


def test_random_walk_loses_cost():
    rng = np.random.default_rng(0)
    out = []
    for _ in range(40):
        mid = 2000 + np.cumsum(rng.choice([-0.05, 0.05], 20000))
        bid, ask = mk(mid, 0.15)
        out.append(pnl(sar(bid, ask, 1.0)))
    r = np.concatenate(out)
    gross = r + 0.07
    # on a symmetric random walk the gross result per trade is about -spread (crossed once per trade)
    assert abs(gross.mean() + 0.15) < 0.05


def test_chunk_boundary():
    # long move longer than the first chunk, reversal far away
    mid = np.r_[np.linspace(100, 110, 3000), np.linspace(110, 108, 300)]
    bid, ask = mk(mid, 0.0)
    tr = sar(bid, ask, 1.0)
    assert tr[0][0] == 1
    assert np.isclose(tr[0][4], 109.0, atol=0.01)
