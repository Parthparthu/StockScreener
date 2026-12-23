"""Unit tests for app.analytics.indicators."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.analytics.indicators import (
    compute_atr,
    compute_ema,
    compute_rsi,
    compute_sma,
    compute_stock_indicators,
)


def test_rsi_insufficient_data_returns_none():
    assert compute_rsi(pd.Series([100.0] * 14), period=14) is None
    assert compute_rsi(pd.Series(dtype=float), period=14) is None


def test_rsi_flat_price_returns_neutral_50():
    closes = pd.Series([100.0] * 30)
    assert compute_rsi(closes, period=14) == 50.0


def test_rsi_strictly_rising_returns_100():
    closes = pd.Series([float(100 + i) for i in range(30)])
    assert compute_rsi(closes, period=14) == 100.0


def test_rsi_wilder_sma_seed_matches_reference():
    # Known sequence: alternating +2, -1 over 20 bars
    vals = [100.0]
    for i in range(25):
        vals.append(vals[-1] + (2.0 if i % 2 == 0 else -1.0))
    rsi = compute_rsi(pd.Series(vals), period=14)
    assert rsi is not None
    assert 60.0 < rsi < 75.0


def test_sma_ema_and_atr():
    dates = pd.bdate_range("2026-01-01", periods=220)
    closes = pd.Series(np.linspace(100.0, 200.0, 220), index=dates)
    df = pd.DataFrame(
        {
            "Open": closes - 1.0,
            "High": closes + 2.0,
            "Low": closes - 2.0,
            "Close": closes,
            "Volume": np.full(220, 1_000_000.0),
        },
        index=dates,
    )

    sma50 = compute_sma(df["Close"], 50)
    sma200 = compute_sma(df["Close"], 200)
    ema20 = compute_ema(df["Close"], 20)
    atr14 = compute_atr(df, 14)

    assert sma50 is not None and sma200 is not None
    assert sma50 > sma200  # uptrend
    assert ema20 is not None and ema20 > sma50
    assert atr14 == pytest.approx(4.0, abs=0.2)


def test_completed_vs_provisional_relative_volume():
    dates = pd.bdate_range("2026-01-01", periods=25)
    vols = [1000.0] * 24 + [3000.0]  # last completed session is 3.0x
    completed_df = pd.DataFrame(
        {
            "Open": [100.0] * 25,
            "High": [102.0] * 25,
            "Low": [98.0] * 25,
            "Close": [101.0] * 25,
            "Volume": vols,
        },
        index=dates,
    )
    provisional_df = pd.DataFrame(
        {
            "Open": [101.0],
            "High": [102.0],
            "Low": [100.0],
            "Close": [101.5],
            "Volume": [200.0],  # tiny early-session volume
        },
        index=pd.DatetimeIndex(["2026-02-05"]),
    )

    ind = compute_stock_indicators(
        completed_df=completed_df,
        provisional_df=provisional_df,
        week52_high_quote=110.0,
    )
    # Completed-session volume_ratio remains 3.0 (not distorted by incomplete intraday bar)
    assert ind["volume_ratio"] == 3.0
    assert ind["avg_volume_20d"] == 1000.0
    assert ind["provisional_volume_ratio"] is not None
    assert ind["provisional_volume_ratio"] < 0.3
    assert ind["avg_traded_value_20d"] is not None
    assert ind["sma_20"] is not None
    assert ind["sma_50"] is None
    assert "sma_50" in ind["unavailable_reasons"]
    assert "sma_200" in ind["unavailable_reasons"]
    assert ind["week52_high_computed"] == 102.0
    assert ind["week52_low_computed"] == 98.0
    assert ind["distance_from_52w_high_pct"] == pytest.approx(-8.18, abs=0.05)
