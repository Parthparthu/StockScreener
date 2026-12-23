"""Unit tests for app.data.validator."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.api.schemas import FundamentalRecord
from app.data.validator import validate_fundamentals, validate_ohlcv


def _make_valid_ohlcv(periods: int = 30, end_date: str = "2026-12-22") -> pd.DataFrame:
    dates = pd.bdate_range(end=end_date, periods=periods)
    base = np.linspace(100.0, 120.0, periods)
    return pd.DataFrame(
        {
            "Open": base - 0.5,
            "High": base + 1.5,
            "Low": base - 1.5,
            "Close": base,
            "Volume": np.full(periods, 50_000.0),
        },
        index=dates,
    )


def test_rejects_empty_or_missing_columns():
    res = validate_ohlcv("TEST.NS", "NSE", pd.DataFrame())
    assert res.validation_status == "rejected"
    assert res.validation_state == "INVALID"
    assert res.freshness_status == "unavailable"
    assert len(res.details) >= 1 and res.details[0].message


def test_insufficient_history_state():
    df = _make_valid_ohlcv(periods=10, end_date="2026-12-22")
    res = validate_ohlcv(
        "TEST.NS", "NSE", df, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res.validation_status == "rejected"
    assert res.validation_state == "INSUFFICIENT_HISTORY"
    assert any("minimum 16" in d.message for d in res.details)


def test_rejects_non_positive_price_and_negative_volume():
    df = _make_valid_ohlcv()
    df.iloc[5, df.columns.get_loc("Close")] = 0.0
    res_price = validate_ohlcv(
        "TEST.NS", "NSE", df, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res_price.validation_status == "rejected"
    assert "invalid_non_positive_price" in res_price.issues

    df2 = _make_valid_ohlcv()
    df2.iloc[5, df2.columns.get_loc("Volume")] = -10.0
    res_vol = validate_ohlcv(
        "TEST.NS", "NSE", df2, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res_vol.validation_status == "rejected"
    assert "negative_volume" in res_vol.issues


def test_rejects_inconsistent_latest_ohlc():
    df = _make_valid_ohlcv()
    df.iloc[-1, df.columns.get_loc("High")] = 50.0  # High < Low
    res = validate_ohlcv(
        "TEST.NS", "NSE", df, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res.validation_status == "rejected"
    assert "inconsistent_ohlc_bars" in res.issues


def test_deduplicates_and_sorts_out_of_order_timestamps():
    df = _make_valid_ohlcv()
    df_dup = pd.concat([df.iloc[::-1], df.iloc[-1:]])
    res = validate_ohlcv(
        "TEST.NS", "NSE", df_dup, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res.validation_status == "warning"
    assert "out_of_order_timestamps" in res.issues
    assert "duplicate_timestamps" in res.issues
    assert res.completed_df.index.is_monotonic_increasing
    assert not res.completed_df.index.has_duplicates


def test_flags_unexpected_price_jump():
    df = _make_valid_ohlcv()
    df.iloc[-1, df.columns.get_loc("Close")] *= 1.8
    df.iloc[-1, df.columns.get_loc("High")] = df.iloc[-1]["Close"] + 1.0
    res = validate_ohlcv(
        "TEST.NS", "NSE", df, now_utc=datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    )
    assert res.has_price_jump_warning is True
    assert "unexpected_price_jump_or_split_check" in res.issues


def test_splits_incomplete_intraday_bar_when_nse_session_open():
    # 2026-12-23 05:30 UTC == 11:00 IST (NSE open)
    now_nse_open = datetime(2026, 12, 23, 5, 30, tzinfo=timezone.utc)
    df = _make_valid_ohlcv(periods=25, end_date="2026-12-23")
    res = validate_ohlcv("RELIANCE.NS", "NSE", df, now_utc=now_nse_open)

    assert res.is_provisional_candle is True
    assert res.provisional_df is not None and len(res.provisional_df) == 1
    assert len(res.completed_df) == 24
    assert res.last_candle_at == "2026-12-22"
    assert res.freshness_status == "delayed"


def test_flags_stale_data():
    df = _make_valid_ohlcv(periods=25, end_date="2026-12-01")
    now_utc = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    res = validate_ohlcv("TEST.NS", "NSE", df, now_utc=now_utc, stale_after_days=5)
    assert res.freshness_status == "stale"
    assert res.validation_state == "STALE"


def test_validate_fundamentals_missing_non_positive_and_currency_mismatch():
    now_dt = datetime.now(timezone.utc)

    missing_rec = FundamentalRecord(symbol="A.NS", provider="test", retrieved_at=now_dt)
    clean_missing, issues_missing, details_missing = validate_fundamentals("NSE", missing_rec)
    assert clean_missing.pe_ratio is None
    assert clean_missing.pe_status == "missing"
    assert "missing_pe_ratio" in issues_missing
    assert len(details_missing) >= 1

    neg_rec = FundamentalRecord(
        symbol="B.NS",
        provider="test",
        retrieved_at=now_dt,
        pe_ratio=-12.5,
        currency="USD",
        market_cap=1000,
    )
    clean_neg, issues_neg, details_neg = validate_fundamentals("NSE", neg_rec)
    assert clean_neg.pe_status == "non_positive"
    assert clean_neg.market_cap is None  # cleared due to INR vs USD mismatch
    assert any("currency_mismatch" in i for i in issues_neg)
    assert any("Expected INR" in d.message for d in details_neg)


def test_exchange_holiday_calendar_is_explicit_fallback():
    from datetime import date
    from app.data.provider import is_trading_day, last_completed_trading_session

    assert is_trading_day("NSE", date(2026, 1, 26)) is False  # Republic Day
    assert is_trading_day("NYSE", date(2026, 6, 19)) is False  # Juneteenth
    session_dt, note = last_completed_trading_session(
        "NSE", datetime(2026, 1, 26, 10, 0, tzinfo=timezone.utc)
    )
    assert session_dt == date(2026, 1, 23)  # previous Friday
    assert "fallback" in note.lower()
