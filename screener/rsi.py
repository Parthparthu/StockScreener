"""
screener/rsi.py
---------------
RSI (Relative Strength Index) calculation using Wilder's smoothing.
"""

import numpy as np
import pandas as pd


def compute_rsi(prices: pd.Series, period: int = 14) -> float | None:
    """
    Compute the RSI for the most recent bar using Wilder's smoothing.

    Args:
        prices: A pandas Series of closing prices (oldest → newest).
        period: Look-back period (default 14).

    Returns:
        RSI value as a float (0–100), or None if insufficient data.
    """
    if prices is None or len(prices) < period + 1:
        return None

    closes = prices.dropna()
    if len(closes) < period + 1:
        return None

    delta = closes.diff().dropna()

    gains = delta.clip(lower=0)
    losses = (-delta).clip(lower=0)

    # Wilder's smoothed average (equivalent to EMA with alpha = 1/period)
    avg_gain = gains.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    last_avg_gain = avg_gain.iloc[-1]
    last_avg_loss = avg_loss.iloc[-1]

    if last_avg_loss == 0:
        return 100.0

    rs = last_avg_gain / last_avg_loss
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi), 2)
