"""
app/analytics/indicators.py
---------------------------
Single source of truth for all technical and liquidity indicator calculations.
All calculations operate strictly on validated, completed daily OHLCV candles
unless explicitly marked as provisional intraday metrics.
"""

from __future__ import annotations

import math
import pandas as pd


def _finite_or_none(val: float | None, digits: int = 2) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return round(f, digits) if math.isfinite(f) else None


def compute_rsi(prices: pd.Series, period: int = 14) -> float | None:
    """
    Compute Wilder's 14-period RSI seeded with an initial simple moving average.

    Edge cases:
      - Insufficient data (< period + 1 non-NaN closes) -> None
      - Flat series (avg_gain == 0 and avg_loss == 0) -> 50.0 (neutral)
      - Zero losses with positive gains -> 100.0
    """
    if prices is None:
        return None
    closes = pd.to_numeric(prices, errors="coerce").dropna()
    if len(closes) < period + 1:
        return None

    deltas = closes.diff().dropna()
    gains = deltas.clip(lower=0.0).to_numpy(dtype=float)
    losses = (-deltas).clip(lower=0.0).to_numpy(dtype=float)

    avg_gain = float(gains[:period].mean())
    avg_loss = float(losses[:period].mean())

    for idx in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + float(gains[idx])) / period
        avg_loss = (avg_loss * (period - 1) + float(losses[idx])) / period

    if avg_gain == 0.0 and avg_loss == 0.0:
        return 50.0
    if avg_loss == 0.0:
        return 100.0

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return _finite_or_none(rsi, 2)


def compute_sma(series: pd.Series, window: int) -> float | None:
    """Compute Simple Moving Average at the latest bar, or None if insufficient bars."""
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < window:
        return None
    return _finite_or_none(float(clean.iloc[-window:].mean()), 2)


def compute_ema(series: pd.Series, span: int) -> float | None:
    """Compute Exponential Moving Average at the latest bar, or None if insufficient bars."""
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < span:
        return None
    ema_series = clean.ewm(span=span, adjust=False).mean()
    return _finite_or_none(float(ema_series.iloc[-1]), 2)


def compute_atr(df: pd.DataFrame, period: int = 14) -> float | None:
    """Compute Wilder's Average True Range (ATR) on validated OHLC candles."""
    if df is None or df.empty or len(df) < period + 1:
        return None

    high = pd.to_numeric(df["High"], errors="coerce")
    low = pd.to_numeric(df["Low"], errors="coerce")
    close = pd.to_numeric(df["Close"], errors="coerce")
    prev_close = close.shift(1)

    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1).dropna()

    if len(tr) < period:
        return None

    tr_vals = tr.to_numpy(dtype=float)
    atr = float(tr_vals[:period].mean())
    for idx in range(period, len(tr_vals)):
        atr = (atr * (period - 1) + float(tr_vals[idx])) / period

    return _finite_or_none(atr, 2)


def compute_stock_indicators(
    *,
    completed_df: pd.DataFrame,
    provisional_df: pd.DataFrame | None = None,
    week52_high_quote: float | None = None,
    volume_avg_days: int = 20,
    rsi_period: int = 14,
    atr_period: int = 14,
) -> dict[str, float | None]:
    """
    Compute all Milestone 1 technical & liquidity metrics from completed daily bars.
    Provisional intraday volume ratio is tracked separately and never mixed into
    completed-session `volume_ratio`.
    """
    close = pd.to_numeric(completed_df["Close"], errors="coerce").dropna()
    volume = pd.to_numeric(completed_df["Volume"], errors="coerce").dropna()
    high = pd.to_numeric(completed_df["High"], errors="coerce").dropna()

    current_price = float(close.iloc[-1])
    prev_close = float(close.iloc[-2]) if len(close) >= 2 else None
    day_change_pct = (
        round((current_price - prev_close) / prev_close * 100.0, 2)
        if prev_close and prev_close > 0
        else None
    )

    # Completed-session relative volume: latest completed bar / prior 20 completed bars
    latest_completed_vol = float(volume.iloc[-1])
    past_volumes = volume.iloc[-(volume_avg_days + 1):-1]
    if len(past_volumes) >= 5:
        avg_vol = float(past_volumes.mean())
        volume_ratio = _finite_or_none(latest_completed_vol / avg_vol, 2) if avg_vol > 0 else None
    else:
        volume_ratio = None

    # Optional clearly-labeled provisional intraday volume ratio
    provisional_volume_ratio: float | None = None
    if provisional_df is not None and not provisional_df.empty:
        prov_vol = float(pd.to_numeric(provisional_df["Volume"], errors="coerce").iloc[-1])
        completed_window = volume.iloc[-volume_avg_days:]
        if len(completed_window) >= 5:
            completed_avg = float(completed_window.mean())
            if completed_avg > 0 and math.isfinite(prov_vol):
                provisional_volume_ratio = _finite_or_none(prov_vol / completed_avg, 2)

    # Average traded value over last `volume_avg_days` completed sessions
    traded_values = (close * volume).dropna().iloc[-volume_avg_days:]
    avg_traded_value_20d = (
        _finite_or_none(float(traded_values.mean()), 2)
        if len(traded_values) >= 5
        else None
    )

    # 52-week high distance
    hist_52w_high = float(high.iloc[-252:].max()) if not high.empty else None
    ref_52w_high = week52_high_quote if (week52_high_quote and week52_high_quote > 0) else hist_52w_high
    dist_52w_high_pct = (
        _finite_or_none((current_price - ref_52w_high) / ref_52w_high * 100.0, 2)
        if ref_52w_high and ref_52w_high > 0
        else None
    )

    return {
        "price": _finite_or_none(current_price, 2),
        "day_change_pct": _finite_or_none(day_change_pct, 2),
        "volume_ratio": volume_ratio,
        "provisional_volume_ratio": provisional_volume_ratio,
        "rsi": compute_rsi(close, period=rsi_period),
        "sma_50": compute_sma(close, 50),
        "sma_200": compute_sma(close, 200),
        "ema_20": compute_ema(close, 20),
        "atr_14": compute_atr(completed_df, period=atr_period),
        "avg_traded_value_20d": avg_traded_value_20d,
        "distance_from_52w_high_pct": dist_52w_high_pct,
    }
