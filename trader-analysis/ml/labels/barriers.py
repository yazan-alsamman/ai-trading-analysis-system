"""Triple-barrier outcomes on the M1 path. Pure arithmetic on arrays; no bar access.

Main (cost-free): both directions enter at the BID close and both are checked on the BID path, so
a short is the exact mirror of a long. Cost-inclusive (sensitivity): a long enters at the ask (bid
close + spread) and is checked on the BID path; a short enters at the bid close and is checked on
the ASK path (bid + the bar's spread). Profit barrier at ``x * R`` from the entry price, loss
barrier at ``1 * R``. A bar that touches both barriers is
AMBIGUOUS (the order inside the minute is unknown). The window is the T bars that open in
[t, t + T).
"""

import numpy as np

LOSS, PROFIT, TIMEOUT, AMBIGUOUS = 0, 1, 2, 3
NAMES = {LOSS: "loss", PROFIT: "profit", TIMEOUT: "timeout", AMBIGUOUS: "ambiguous"}


def entry_price(close_bid, spread, direction: int, scale: float):
    """Long: ask = bid close + spread. Short: bid close."""
    return close_bid + spread * scale if direction > 0 else np.asarray(close_bid, dtype=float)


def first_touch(high, low, spread, close_bid, entry_spread, r, direction, x, scale, *, costed):
    """Outcome and time of the first touch for each entry.

    ``high``, ``low``, ``spread``: (n, T) bid high, bid low and the bar's spread (price units) of
    the T bars from the entry; ``close_bid``, ``entry_spread``, ``r``: (n,). ``costed`` False: the
    cost-free main label (spread arguments unused). Returns the outcome
    code (n,), the number of bars used up to and including the touching bar (n,), which is T for
    a timeout, and the entry price (n,)."""
    window = high.shape[1]
    if not costed:
        entry = np.asarray(close_bid, dtype=float)
        if direction > 0:
            profit = high >= (entry + x * r)[:, None]
            loss = low <= (entry - r)[:, None]
        else:
            profit = low <= (entry - x * r)[:, None]
            loss = high >= (entry + r)[:, None]
    elif direction > 0:
        entry = entry_price(close_bid, entry_spread, direction, scale)
        profit = high >= (entry + x * r)[:, None]
        loss = low <= (entry - r)[:, None]
    else:
        entry = entry_price(close_bid, entry_spread, direction, scale)
        ask = spread * scale
        profit = (low + ask) <= (entry - x * r)[:, None]
        loss = (high + ask) >= (entry + r)[:, None]
    p_at = np.where(profit.any(axis=1), profit.argmax(axis=1), window)
    l_at = np.where(loss.any(axis=1), loss.argmax(axis=1), window)
    outcome = np.full(len(high), TIMEOUT, dtype=np.int8)
    outcome[p_at < l_at] = PROFIT
    outcome[l_at < p_at] = LOSS
    outcome[(p_at == l_at) & (p_at < window)] = AMBIGUOUS
    first = np.minimum(p_at, l_at)
    used = np.where(first < window, first + 1, window)
    return outcome, used, entry


def label_of(outcome: np.ndarray) -> np.ndarray:
    """1 profit, 0 loss or timeout, -1 where there is no label (ambiguous)."""
    out = np.zeros(len(outcome), dtype=np.int8)
    out[outcome == PROFIT] = 1
    out[outcome == AMBIGUOUS] = -1
    return out
