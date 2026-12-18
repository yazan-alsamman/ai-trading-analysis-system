"""The features of candidates at times ``t`` (UTC minutes), from one period's bars.

``Context`` holds a period's dense series, its timeframe bars and sessions. ``base_features``
returns every feature in its UNSIGNED form for a set of entry times; ``signed`` turns that into
the long or the short row. Nothing here reads a bar that had not closed at ``t``: every window is
cut at the number of bars closed at ``t`` (``TfBars.closed_count``).
"""

import numpy as np

from ml.config import ModelConfig
from ml.features import bars as bars_mod
from ml.features import sessions as sess_mod
from ml.features.bars import TfBars
from ml.features.calendar_features import CalendarIndex
from ml.features.spec import DIRECTION, HORIZON, feature_defs, levels
from ml.labels import atr as atr_mod
from ml.labels.series import Series

NAN = np.nan


class Context:
    def __init__(self, series: Series, config: ModelConfig, calendar: CalendarIndex) -> None:
        self.s, self.config, self.calendar = series, config, calendar
        self.zone = config.market["reference_timezone"]
        self.offsets = bars_mod.server_offsets(series.base, series.size, self.zone)
        self._tf: dict[str, tuple[TfBars, TfBars]] = {}
        self._roll: dict[tuple, np.ndarray] = {}
        self._run: dict[str, np.ndarray] = {}
        self.sessions = sess_mod.compute(series, config)
        self.week_open = sess_mod.week_open_index(series)
        self.ny_offset = bars_mod.server_offsets(
            series.base, series.size, config.market["schedule_zone"]
        )

    def pair(self, tf: str) -> tuple[TfBars, TfBars]:
        """(full, ok): every scheduled bar with its defects, and the bars without defects."""
        if tf not in self._tf:
            self._tf[tf] = bars_mod.build(
                self.s, tf, self.zone, self.config.features["max_missing_share"], self.offsets
            )
        return self._tf[tf]

    def rolling(self, tf: str, kind: str, n: int) -> np.ndarray:
        """Extreme of ``kind`` (high max, low min, close mean) over every ``n`` consecutive
        ok bars: entry ``i`` covers ok bars ``i .. i+n-1``."""
        key = (tf, kind, n)
        if key not in self._roll:
            b = self.pair(tf)[1]
            view = np.lib.stride_tricks.sliding_window_view
            if kind == "high":
                self._roll[key] = view(b.high, n).max(axis=1)
            elif kind == "low":
                self._roll[key] = view(b.low, n).min(axis=1)
            else:
                self._roll[key] = view(b.close, n).mean(axis=1)
        return self._roll[key]

    def run(self, tf: str) -> np.ndarray:
        if tf not in self._run:
            self._run[tf] = _signed_run(self.pair(tf)[1], self.config.features["consecutive_cap"])
        return self._run[tf]


def _signed_run(b: TfBars, cap: int) -> np.ndarray:
    """Per bar: the number of consecutive same-colour candles ending there, signed (+ up)."""
    body = b.close - b.open
    sign = np.where(np.isnan(body), 0, np.sign(body)).astype(np.int64)
    n = len(sign)
    change = np.ones(n, dtype=bool)
    change[1:] = sign[1:] != sign[:-1]
    change |= sign == 0
    index = np.arange(n)
    start = np.maximum.accumulate(np.where(change, index, 0))
    return np.minimum(index - start + 1, cap) * sign


def c01_stats(b: TfBars, closed: np.ndarray, config: ModelConfig) -> dict[str, np.ndarray]:
    """Rule C01's trend over the last ``warmup_bars`` closed bars of ``b`` (``closed`` = how many
    closed): the EMA seeded at the window's first close (as ``app.context.indicators.ema``), the
    ATR (``labels.atr.wilder_atr``, equal to ``indicators.atr``), distance, slope and state. NaN
    where fewer bars than the window have closed."""
    ctx = config.context
    window, period, slope_bars = ctx["warmup_bars"], ctx["atr_period"], ctx["slope_bars"]
    n = len(closed)
    out = {k: np.full(n, NAN) for k in ("ema_dist", "ema_slope", "trend_state", "atr", "close")}
    ok = closed >= window
    if not ok.any():
        return out
    ci = closed[ok]
    first = ci - window
    alpha = 2 / (ctx["ema_period"] + 1)
    ema = b.close[first].copy()
    base = None
    for j in range(1, window):
        ema = ema + alpha * (b.close[first + j] - ema)
        if j == window - 1 - slope_bars:
            base = ema.copy()
    atr = atr_mod.wilder_atr(b, ci, window, period)
    close = b.close[ci - 1]
    good = atr > 0
    dist = (close - ema) / atr
    slope = (ema - base) / atr
    state = np.zeros(len(ci))
    state[(close > ema) & (slope >= ctx["slope_min"])] = 1.0
    state[(close < ema) & (slope <= -ctx["slope_min"])] = -1.0
    for key, value in (
        ("ema_dist", dist), ("ema_slope", slope), ("trend_state", state), ("atr", atr),
        ("close", close),
    ):  # fmt: skip
        column = np.full(n, NAN)
        column[ok] = np.where(good, value, NAN)
        out[key] = column
    return out


def level_features(ctx: Context, tf: str, k: int, full_closed: np.ndarray) -> dict[str, np.ndarray]:
    """The per-timeframe features of level ``k``. ``full_closed``: for each entry, how many bars of
    the full sequence had closed. A feature is NaN if a bar of its look-back is defective."""
    cfg, f = ctx.config, ctx.config.features
    full, ok_bars = ctx.pair(tf)
    closed = full_closed - full.defect_cum[full_closed]  # closed bars without defect
    stats = c01_stats(ok_bars, closed, cfg)
    p = f"tf{k}_"
    k_ema, k_atr = 3 * cfg.context["ema_period"], 3 * cfg.context["atr_period"]

    def gate(bars: int, value: np.ndarray) -> np.ndarray:
        return np.where(full.clean(full_closed, bars), value, NAN)

    atr, close = gate(k_atr, stats["atr"]), stats["close"]
    out = {
        p + "ema_dist": gate(k_ema, stats["ema_dist"]),
        p + "ema_slope": gate(k_ema, stats["ema_slope"]),
        p + "trend_state": gate(k_ema, stats["trend_state"]),
        p + "atr_pct": atr / close * 100,
    }
    have = ~np.isnan(stats["atr"])
    last = np.where(have, closed - 1, 0)
    for n in f["ret_bars"]:
        back = np.where(have, closed - 1 - n, 0)
        out[p + f"ret_{n}"] = gate(
            max(k_atr, n), (ok_bars.close[last] - ok_bars.close[back]) / stats["atr"]
        )
    for n in f["range_bars"]:
        where = np.where(have, closed - n, 0)
        lo, hi = ctx.rolling(tf, "low", n)[where], ctx.rolling(tf, "high", n)[where]
        with np.errstate(invalid="ignore", divide="ignore"):
            pos = np.where(hi > lo, (close - lo) / (hi - lo), NAN)
        out[p + f"range_pos_{n}"] = gate(n, np.where(have, pos, NAN))
    n = f["swing_bars"]
    where = np.where(have, closed - n, 0)
    for name, value in (
        ("swing_high_dist", ctx.rolling(tf, "high", n)[where] - close),
        ("swing_low_dist", close - ctx.rolling(tf, "low", n)[where]),
    ):
        out[p + name] = gate(max(k_atr, n), value / stats["atr"])
    out["_atr"], out["_closed"], out["_have"] = atr, closed, have
    return out


def base_features(ctx: Context, t: np.ndarray, horizon: str) -> dict[str, np.ndarray]:
    """Every feature at entry minutes ``t``, unsigned, as float64 arrays."""
    config, f, s = ctx.config, ctx.config.features, ctx.s
    tfs = levels(config, horizon)
    t = np.asarray(t, dtype=np.int64)
    out: dict[str, np.ndarray] = {}
    tf0 = {}
    for k, tf in enumerate(tfs):
        full_closed = ctx.pair(tf)[0].closed_count(t)
        uniq, inverse = np.unique(full_closed, return_inverse=True)
        part = level_features(ctx, tf, k, uniq)
        for name, value in part.items():
            if name.startswith("_"):
                if k == 0:
                    tf0[name] = value[inverse]
            else:
                out[name] = value[inverse]
        if k == 0:
            tf0["full_closed"] = full_closed
    # --- tf0 volatility ratio, extension, consecutive candles
    tf0_full, tf0_ok = ctx.pair(tfs[0])
    closed, atr, have = tf0["_closed"], tf0["_atr"], tf0["_have"]
    period, mult = f["atr_long_period"], f["atr_window_multiple"]
    window = period * mult
    long_ok = tf0_full.clean(tf0["full_closed"], window) & have & (closed >= window)
    ratio = np.full(len(t), NAN)
    if long_ok.any():
        atr_long = atr_mod.wilder_atr(tf0_ok, closed[long_ok], window, period)
        ratio[long_ok] = atr[long_ok] / atr_long
    out["tf0_atr_ratio"] = ratio
    n = f["extension_bars"]
    mean = ctx.rolling(tfs[0], "close", n)[np.where(have, closed - n, 0)]
    close0 = tf0_ok.close[np.where(have, closed - 1, 0)]
    out["tf0_ext_sma"] = np.where(have, (close0 - mean) / atr, NAN)
    cap = f["consecutive_cap"]
    run = ctx.run(tfs[0])[np.where(have, closed - 1, 0)].astype(float)
    out["tf0_consec_candles"] = np.where(tf0_full.clean(tf0["full_closed"], cap) & have, run, NAN)
    # --- session and calendar
    ti = t - s.base
    sess = ctx.sessions
    out["session"] = sess.code[ti].astype(float)
    running = sess.open_idx[ti] >= 0
    out["min_since_session_open"] = np.where(running, sess.since_open[ti], NAN).astype(float)
    opened = np.where(running, sess.open_idx[ti], 0)
    clean = running & (s.bad_cum[ti] - s.bad_cum[opened] == 0)
    typical = sess.typical[ti]
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = sess.range_so_far[ti] / typical
    out["session_range_ratio"] = np.where(clean & (typical > 0), ratio, NAN)
    local = t + ctx.ny_offset[ti]
    out["dow_ny"] = ((local // 1440 + 3) % 7).astype(float)  # 1970-01-01 was a Thursday
    week = ctx.week_open[ti]
    since_week = s.open_rank[ti] - s.open_rank[np.maximum(week, 0)]
    out["min_since_week_open"] = np.where(week >= 0, since_week, NAN)
    out.update(ctx.calendar.query(t))
    return out


def signed(base: dict[str, np.ndarray], direction: int, horizon: str, config: ModelConfig):
    """The row values for one trade direction: directional features times the direction."""
    n = len(next(iter(base.values())))
    out = {}
    for d in feature_defs(config):
        if d.name == DIRECTION:
            out[d.name] = np.full(n, float(direction))
        elif d.name == HORIZON:
            continue
        else:
            out[d.name] = base[d.name] * direction if d.directional else base[d.name]
    return out
