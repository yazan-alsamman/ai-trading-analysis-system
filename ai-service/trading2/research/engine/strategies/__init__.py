"""Strategy registry. A strategy is a function (bars, **params) -> signals
DataFrame with engine.sim.SIGNAL_COLUMNS:
  bar     M1 position where the decision is made (uses data up to that bar's close)
  side    +1 long, -1 short
  kind    market | stop | limit
  price   trigger price for stop/limit (NaN for market)
  sl, tp  absolute prices (tp may be NaN)
  expiry  bars the order stays alive (market = 1)
  atr     reference volatility in price units (trailing distance unit)
  tag     free text
  grade   risk multiplier (A=1.5, B=1.0, C=0.5 by default)
"""
from .daily_open_drift import daily_open_drift
from .range_breakout import range_breakout
from .sweep_reversal import sweep_reversal

REGISTRY = {
    "daily_open_drift": daily_open_drift,
    "range_breakout": range_breakout,
    "sweep_reversal": sweep_reversal,
}
