"""Feature registry v1: name -> (group, mirror rule, definition).

Every feature is computed at the decision time t_dec (close of M1 bar i) from information
available then: M1 windows end at bar i inclusive; higher timeframes use only completed bars
(avail_utc <= t_dec); day levels use the New-York trading day (gold_ai/data/calendar.py).
Price distances are in units of sigma15 (ATR14 of completed M15 bars) unless stated.

Mirror rules turn a BUY-view feature into its SELL view (blueprint §5.5):
  none       same value for both sides
  neg        x -> -x
  one_minus  x -> 1 - x            (positions inside a range, 0..1)
  swap:NAME  x -> value of NAME    (e.g. distance to high <-> distance to low)
"""
from __future__ import annotations

VERSION = "features_v1"

_R = [
    # ---- A. price and returns (M1), z = move / (sigma15 * sqrt(n/15))
    *[(f"ret_{n}", "price", "neg", f"close_i - close_(i-{n}), z-scaled") for n in (1, 5, 15, 30, 60, 120, 240)],
    ("streak", "price", "neg", "signed count of consecutive same-direction M1 closes"),
    *[(f"pos_{n}", "price", "one_minus", f"(close - low_{n}) / (high_{n} - low_{n}) over the last {n} M1 bars") for n in (60, 240)],
    *[(f"dhi_{n}", "price", f"swap:dlo_{n}", f"(high_{n} - close) / sigma15") for n in (60, 240)],
    *[(f"dlo_{n}", "price", f"swap:dhi_{n}", f"(close - low_{n}) / sigma15") for n in (60, 240)],
    *[(f"{tf}_body", "price", "neg", f"last completed {tf} bar: (close - open) / range") for tf in ("m5", "m15")],
    *[(f"{tf}_uwick", "price", f"swap:{tf}_lwick", f"last completed {tf} bar: upper wick / range") for tf in ("m5", "m15")],
    *[(f"{tf}_lwick", "price", f"swap:{tf}_uwick", f"last completed {tf} bar: lower wick / range") for tf in ("m5", "m15")],
    *[(f"{tf}_range", "price", "none", f"last completed {tf} bar: range / sigma15") for tf in ("m5", "m15")],
    # ---- B. volatility
    ("vol_regime", "vol", "none", "sigma15 / median sigma15 of the previous ~20 trading days (M15 bars)"),
    ("rv_ratio", "vol", "none", "realised vol of last 30 M1 returns / last 240 (per-bar)"),
    ("range_60", "vol", "none", "(high_60 - low_60) / sigma15"),
    ("h1_atr_rel", "vol", "none", "ATR14 of completed H1 bars / (sigma15 * 2)"),
    ("dayrange_rel", "vol", "none", "today's range so far / mean daily range of the previous 20 trading days"),
    ("cost_sigma", "vol", "none", "entry spread (price) / sigma15"),
    ("spread_rel", "vol", "none", "spread / mean spread of the last 1440 M1 bars"),
    ("tickvol_rel", "vol", "none", "tick volume of last 15 M1 bars / (last 240 bars / 16)"),
    # ---- C. trend and momentum
    *[(f"ema_{tf}_{n}", "trend", "neg", f"(close - EMA{n} of completed {tf} closes) / sigma15")
      for tf, n in (("m5", 20), ("m5", 50), ("h1", 20), ("h1", 50), ("h4", 20), ("d1", 20))],
    *[(f"slope_{tf}_20", "trend", "neg", f"EMA20({tf}) change over its last 3 bars / sigma15") for tf in ("m5", "h1")],
    *[(f"rsi_{tf}", "trend", "neg", f"(RSI14 of completed {tf} bars - 50) / 50") for tf in ("m5", "h1")],
    ("adx_m15", "trend", "none", "ADX14 of completed M15 bars / 100"),
    ("di_m15", "trend", "neg", "(+DI - -DI) / 100 of completed M15 bars"),
    ("eff_60", "trend", "none", "|close - close_60| / sum |M1 moves| over 60 bars"),
    ("mtf_agree", "trend", "neg", "sign(ret_15)+sign(ret_60)+sign(ret_240)+sign(day return so far)"),
    # ---- D. day structure (NY trading day)
    ("day_ret", "day", "neg", "(close - today's first open) / sigma15"),
    ("day_pos", "day", "one_minus", "position of close inside today's range so far"),
    ("d_prev_hi", "day", "swap:d_prev_lo", "(previous day high - close) / sigma15"),
    ("d_prev_lo", "day", "swap:d_prev_hi", "(close - previous day low) / sigma15"),
    ("d_prev_close", "day", "neg", "(close - previous day close) / sigma15"),
    ("day_gap", "day", "neg", "(today's first open - previous day close) / sigma15"),
    # ---- E. statistics of recent M1 returns
    *[(f"ac1_{n}", "stats", "none", f"lag-1 autocorrelation of M1 returns over {n} bars") for n in (60, 240)],
    ("skew_240", "stats", "neg", "skewness of M1 returns over 240 bars"),
    ("kurt_240", "stats", "none", "excess kurtosis of M1 returns over 240 bars"),
    ("vr5_240", "stats", "none", "variance ratio: var(5-bar returns) / (5 var(1-bar returns)) over 240 bars"),
    # ---- F. time and calendar
    ("tod_sin", "time", "none", "sin(2 pi NY minute of day / 1440)"),
    ("tod_cos", "time", "none", "cos(2 pi NY minute of day / 1440)"),
    ("mins_since_open", "time", "none", "minutes since the trading day opened (18:00 NY)"),
    ("tdow", "time", "none", "weekday of the trading day (Mon=0)"),
    ("to_news_a", "time", "none", "minutes to the next category-A USD release (cap 720)"),
    ("since_news_a", "time", "none", "minutes since the last category-A release (cap 720)"),
    ("to_news_b", "time", "none", "minutes to the next category-B release (cap 720)"),
    # ---- G. cross-asset (M1 closes, last value <= t_dec, ffill at most 5 minutes)
    *[(f"x_{s}_{n}", "cross", "neg", f"{s} return over {n} min / (its 1-day M1 return std * sqrt({n}))")
      for s in ("silver", "dxy", "eurusd", "usdjpy", "spx") for n in (15, 60, 240)],
    ("x_gold_silver_60", "cross", "neg", "gold z-return 60 - silver z-return 60"),
    ("x_corr_dxy_240", "cross", "none", "correlation of gold and DXY M1 returns over 240 bars"),
    ("x_spx_avail", "cross", "none", "1 if the S&P 500 had a bar within the last 5 minutes"),
]

FEATURES = {name: {"group": g, "mirror": mr, "definition": d} for name, g, mr, d in _R}
NAMES = list(FEATURES)


def mirror(df):
    """SELL view of a feature frame computed in the BUY view."""
    out = df.copy()
    for name, spec in FEATURES.items():
        if name not in df:
            continue
        rule = spec["mirror"]
        if rule == "neg":
            out[name] = -df[name]
        elif rule == "one_minus":
            out[name] = 1.0 - df[name]
        elif rule.startswith("swap:"):
            out[name] = df[rule[5:]]
    return out
