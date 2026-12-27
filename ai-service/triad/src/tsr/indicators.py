"""Causal indicators: the value at bar i uses data up to and including bar i only."""
import numpy as np
import pandas as pd


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev_close = df["close"].shift()
    tr = np.maximum(df["high"] - df["low"],
                    np.maximum((df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()))
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
