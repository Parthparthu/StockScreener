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


def compute_52w_range(
    completed_df: pd.DataFrame,
    window: int = 252,
) -> tuple[float | None, float | None]:
    """Compute 52-week high and low from completed daily High/Low bars."""
    if completed_df is None or completed_df.empty:
        return None, None
    high = pd.to_numeric(completed_df["High"], errors="coerce").dropna()
    low = pd.to_numeric(completed_df["Low"], errors="coerce").dropna()
    if high.empty or low.empty:
        return None, None
    return (
        _finite_or_none(float(high.iloc[-window:].max()), 2),
        _finite_or_none(float(low.iloc[-window:].min()), 2),
    )


def compute_stock_indicators(
    *,
    completed_df: pd.DataFrame,
    provisional_df: pd.DataFrame | None = None,
    week52_high_quote: float | None = None,
    volume_avg_days: int = 20,
    rsi_period: int = 14,
    atr_period: int = 14,
) -> dict:
    """
    Compute all Milestone 1 technical & liquidity metrics strictly from completed
    daily bars, plus explicit `unavailable_reasons` explaining any None metric.
    """
    close = pd.to_numeric(completed_df["Close"], errors="coerce").dropna()
    volume = pd.to_numeric(completed_df["Volume"], errors="coerce").dropna()
    n_close = len(close)
    unavailable_reasons: dict[str, str] = {}

    current_price = float(close.iloc[-1])
    prev_close = float(close.iloc[-2]) if n_close >= 2 else None
    day_change_pct = (
        round((current_price - prev_close) / prev_close * 100.0, 2)
        if prev_close and prev_close > 0
        else None
    )
    if day_change_pct is None:
        unavailable_reasons["day_change_pct"] = "Requires at least 2 completed daily candles."

    # Completed-session relative volume:
    # Last Completed Daily Candle Volume / Average Volume of Previous `volume_avg_days` Completed Daily Candles
    latest_completed_vol = float(volume.iloc[-1])
    past_volumes = volume.iloc[-(volume_avg_days + 1):-1]
    if len(past_volumes) >= volume_avg_days:
        avg_vol_prev = float(past_volumes.mean())
        avg_volume_20d = _finite_or_none(avg_vol_prev, 2)
        volume_ratio = (
            _finite_or_none(latest_completed_vol / avg_vol_prev, 2)
            if avg_vol_prev > 0
            else None
        )
        if volume_ratio is None:
            unavailable_reasons["volume_ratio"] = (
                f"Average volume over previous {volume_avg_days} completed sessions is zero."
            )
    else:
        avg_volume_20d = None
        volume_ratio = None
        unavailable_reasons["avg_volume_20d"] = (
            f"Requires {volume_avg_days + 1} completed daily candles; only {len(volume)} available."
        )
        unavailable_reasons["volume_ratio"] = unavailable_reasons["avg_volume_20d"]

    # Optional clearly-labeled provisional intraday volume ratio (never fed into completed signals)
    provisional_volume_ratio: float | None = None
    if provisional_df is not None and not provisional_df.empty:
        prov_vol = float(pd.to_numeric(provisional_df["Volume"], errors="coerce").iloc[-1])
        completed_window = volume.iloc[-volume_avg_days:]
        if len(completed_window) >= volume_avg_days:
            completed_avg = float(completed_window.mean())
            if completed_avg > 0 and math.isfinite(prov_vol):
                provisional_volume_ratio = _finite_or_none(prov_vol / completed_avg, 2)

    # Average traded value over last `volume_avg_days` completed sessions
    traded_values = (close * volume).dropna().iloc[-volume_avg_days:]
    if len(traded_values) >= volume_avg_days:
        avg_traded_value_20d = _finite_or_none(float(traded_values.mean()), 2)
    else:
        avg_traded_value_20d = None
        unavailable_reasons["avg_traded_value_20d"] = (
            f"Requires {volume_avg_days} completed sessions; only {len(traded_values)} available."
        )

    rsi = compute_rsi(close, period=rsi_period)
    if rsi is None:
        unavailable_reasons["rsi"] = (
            f"Requires at least {rsi_period + 1} completed closes; only {n_close} available."
        )
    elif n_close < rsi_period * 2:
        unavailable_reasons["rsi_warmup_note"] = (
            f"RSI computed with limited warm-up ({n_close} bars; >= {rsi_period * 3} recommended)."
        )

    sma_20 = compute_sma(close, 20)
    if sma_20 is None:
        unavailable_reasons["sma_20"] = f"Requires 20 completed closes; only {n_close} available."

    sma_50 = compute_sma(close, 50)
    if sma_50 is None:
        unavailable_reasons["sma_50"] = f"Requires 50 completed closes; only {n_close} available."

    sma_200 = compute_sma(close, 200)
    if sma_200 is None:
        unavailable_reasons["sma_200"] = f"Requires 200 completed closes; only {n_close} available."

    ema_20 = compute_ema(close, 20)
    if ema_20 is None:
        unavailable_reasons["ema_20"] = f"Requires 20 completed closes; only {n_close} available."

    atr_14 = compute_atr(completed_df, period=atr_period)
    if atr_14 is None:
        unavailable_reasons["atr_14"] = (
            f"Requires at least {atr_period + 1} completed OHLC bars; only {len(completed_df)} available."
        )

    hist_52w_high, hist_52w_low = compute_52w_range(completed_df, window=252)
    ref_52w_high = (
        week52_high_quote if (week52_high_quote and week52_high_quote > 0) else hist_52w_high
    )
    dist_52w_high_pct = (
        _finite_or_none((current_price - ref_52w_high) / ref_52w_high * 100.0, 2)
        if ref_52w_high and ref_52w_high > 0
        else None
    )
    if dist_52w_high_pct is None:
        unavailable_reasons["distance_from_52w_high_pct"] = "No valid 52-week high reference available."

    return {
        "price": _finite_or_none(current_price, 2),
        "day_change_pct": _finite_or_none(day_change_pct, 2),
        "volume_ratio": volume_ratio,
        "provisional_volume_ratio": provisional_volume_ratio,
        "avg_volume_20d": avg_volume_20d,
        "rsi": rsi,
        "sma_20": sma_20,
        "sma_50": sma_50,
        "sma_200": sma_200,
        "ema_20": ema_20,
        "atr_14": atr_14,
        "avg_traded_value_20d": avg_traded_value_20d,
        "week52_high_computed": hist_52w_high,
        "week52_low_computed": hist_52w_low,
        "distance_from_52w_high_pct": dist_52w_high_pct,
        "unavailable_reasons": unavailable_reasons,
    }
