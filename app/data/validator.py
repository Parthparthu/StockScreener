"""
app/data/validator.py
---------------------
Strict market-data validation and freshness classification for OHLCV candles
and fundamental snapshots. Produces structured ValidationIssue objects with
human-readable explanations and explicit states:
  VALID | WARNING | INVALID | STALE | INSUFFICIENT_HISTORY
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging

import numpy as np
import pandas as pd

from app.api.schemas import (
    FreshnessStatus,
    FundamentalRecord,
    MarketCode,
    ValidationIssue,
    ValidationState,
    ValidationStatus,
)
from app.data.provider import (
    count_trading_days_between,
    current_exchange_date,
    get_exchange_session,
    is_session_currently_open,
)

logger = logging.getLogger(__name__)

REQUIRED_OHLCV_COLS = ("Open", "High", "Low", "Close", "Volume")


@dataclass
class CandleValidationResult:
    """Validated OHLCV series split into completed and optional provisional candles."""

    symbol: str
    completed_df: pd.DataFrame
    provisional_df: pd.DataFrame | None
    is_provisional_candle: bool
    validation_status: ValidationStatus
    validation_state: ValidationState
    freshness_status: FreshnessStatus
    issues: list[str] = field(default_factory=list)
    details: list[ValidationIssue] = field(default_factory=list)
    last_candle_at: str | None = None
    has_price_jump_warning: bool = False


def _add_issue(
    issues: list[str],
    details: list[ValidationIssue],
    code: str,
    severity: str,
    message: str,
) -> None:
    issues.append(code)
    details.append(ValidationIssue(code=code, severity=severity, message=message))


def _flatten_ohlcv_columns(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        if symbol in df.columns.get_level_values(0):
            return df.xs(symbol, axis=1, level=0, drop_level=True).copy()
        if symbol in df.columns.get_level_values(1):
            return df.xs(symbol, axis=1, level=1, drop_level=True).copy()
        return df.droplevel(1, axis=1).copy()
    return df.copy()


def validate_ohlcv(
    symbol: str,
    market: MarketCode,
    raw_df: pd.DataFrame | None,
    *,
    now_utc: datetime | None = None,
    stale_after_days: int = 5,
    price_jump_warn_pct: float = 50.0,
    min_completed_bars: int = 16,
) -> CandleValidationResult:
    """
    Validate an equity's daily OHLCV DataFrame and separate completed candles
    from any in-progress current trading session candle.
    """
    now_utc = now_utc or datetime.now(timezone.utc)
    df = _flatten_ohlcv_columns(raw_df, symbol) if raw_df is not None else pd.DataFrame()
    issues: list[str] = []
    details: list[ValidationIssue] = []

    if df.empty or any(col not in df.columns for col in REQUIRED_OHLCV_COLS):
        _add_issue(
            issues,
            details,
            "missing_or_incomplete_ohlcv_columns",
            "error",
            f"No complete OHLCV history was returned for {symbol}.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=pd.DataFrame(),
            provisional_df=None,
            is_provisional_candle=False,
            validation_status="rejected",
            validation_state="INVALID",
            freshness_status="unavailable",
            issues=issues,
            details=details,
        )

    df = df[list(REQUIRED_OHLCV_COLS)].copy()

    try:
        idx = pd.to_datetime(df.index)
    except Exception:
        _add_issue(
            issues,
            details,
            "invalid_timestamp_index",
            "error",
            "Candle timestamps could not be parsed as valid dates.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=pd.DataFrame(),
            provisional_df=None,
            is_provisional_candle=False,
            validation_status="rejected",
            validation_state="INVALID",
            freshness_status="unavailable",
            issues=issues,
            details=details,
        )

    if idx.tz is not None:
        idx = idx.tz_convert(get_exchange_session(market).timezone_name).tz_localize(None)
    df.index = idx

    if not df.index.is_monotonic_increasing:
        _add_issue(
            issues,
            details,
            "out_of_order_timestamps",
            "warning",
            "Historical candles were out of chronological order and have been sorted.",
        )
        df = df.sort_index()

    if df.index.has_duplicates:
        _add_issue(
            issues,
            details,
            "duplicate_timestamps",
            "warning",
            "Duplicate candle dates were detected; the latest entry per date was kept.",
        )
        df = df[~df.index.duplicated(keep="last")]

    for col in REQUIRED_OHLCV_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    finite_mask = np.isfinite(df[list(REQUIRED_OHLCV_COLS)]).all(axis=1)
    if not finite_mask.all():
        dropped = int((~finite_mask).sum())
        _add_issue(
            issues,
            details,
            "missing_or_non_finite_ohlcv_rows",
            "warning",
            f"Removed {dropped} row(s) containing NaN, missing, or non-finite values.",
        )
        df = df[finite_mask]

    if df.empty:
        _add_issue(
            issues,
            details,
            "empty_after_cleanup",
            "error",
            "No valid candle rows remained after removing missing or NaN entries.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=pd.DataFrame(),
            provisional_df=None,
            is_provisional_candle=False,
            validation_status="rejected",
            validation_state="INVALID",
            freshness_status="unavailable",
            issues=issues,
            details=details,
        )

    price_cols = ["Open", "High", "Low", "Close"]
    if (df[price_cols] <= 0).any().any():
        _add_issue(
            issues,
            details,
            "invalid_non_positive_price",
            "error",
            "Detected zero or negative OHLC price; series rejected as invalid.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=pd.DataFrame(),
            provisional_df=None,
            is_provisional_candle=False,
            validation_status="rejected",
            validation_state="INVALID",
            freshness_status="unavailable",
            issues=issues,
            details=details,
        )

    if (df["Volume"] < 0).any():
        _add_issue(
            issues,
            details,
            "negative_volume",
            "error",
            "Detected negative traded volume; series rejected as invalid.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=pd.DataFrame(),
            provisional_df=None,
            is_provisional_candle=False,
            validation_status="rejected",
            validation_state="INVALID",
            freshness_status="unavailable",
            issues=issues,
            details=details,
        )

    ohlc_bad = (
        (df["High"] < df["Low"])
        | (df["High"] < df[["Open", "Close"]].max(axis=1))
        | (df["Low"] > df[["Open", "Close"]].min(axis=1))
    )
    if ohlc_bad.any():
        bad_count = int(ohlc_bad.sum())
        if ohlc_bad.iloc[-1] or ohlc_bad.mean() > 0.10:
            _add_issue(
                issues,
                details,
                "inconsistent_ohlc_bars",
                "error",
                f"Detected {bad_count} inconsistent OHLC bar(s) (High/Low outside Open/Close or High < Low); rejected.",
            )
            return CandleValidationResult(
                symbol=symbol,
                completed_df=pd.DataFrame(),
                provisional_df=None,
                is_provisional_candle=False,
                validation_status="rejected",
                validation_state="INVALID",
                freshness_status="unavailable",
                issues=issues,
                details=details,
            )
        _add_issue(
            issues,
            details,
            "inconsistent_ohlc_bars",
            "warning",
            f"Dropped {bad_count} isolated historical bar(s) with inconsistent OHLC bounds.",
        )
        df = df[~ohlc_bad]

    # Exclude incomplete current trading session bar from completed daily signals
    exch_today = current_exchange_date(market, now_utc)
    session_open = is_session_currently_open(market, now_utc)
    latest_bar_date = df.index[-1].date()

    provisional_df: pd.DataFrame | None = None
    is_provisional = False
    if session_open and latest_bar_date == exch_today:
        is_provisional = True
        provisional_df = df.iloc[-1:].copy()
        completed_df = df.iloc[:-1].copy()
        _add_issue(
            issues,
            details,
            "incomplete_intraday_bar_excluded_from_completed_signals",
            "info",
            "Today's session is still open; incomplete bar excluded from completed-day metrics.",
        )
    else:
        completed_df = df

    if len(completed_df) < min_completed_bars:
        _add_issue(
            issues,
            details,
            "insufficient_completed_history",
            "error",
            f"Only {len(completed_df)} completed daily bar(s) available; minimum {min_completed_bars} required.",
        )
        return CandleValidationResult(
            symbol=symbol,
            completed_df=completed_df,
            provisional_df=provisional_df,
            is_provisional_candle=is_provisional,
            validation_status="rejected",
            validation_state="INSUFFICIENT_HISTORY",
            freshness_status="unavailable",
            issues=issues,
            details=details,
            last_candle_at=(
                completed_df.index[-1].date().isoformat() if not completed_df.empty else None
            ),
        )

    pct_jumps = completed_df["Close"].pct_change().abs() * 100.0
    max_jump = float(pct_jumps.dropna().max()) if not pct_jumps.dropna().empty else 0.0
    has_jump = max_jump >= price_jump_warn_pct
    if has_jump:
        _add_issue(
            issues,
            details,
            "unexpected_price_jump_or_split_check",
            "warning",
            (
                f"Detected single-day move of {max_jump:.1f}% (>= {price_jump_warn_pct:.0f}%). "
                "May be a legitimate corporate action (split/bonus/demerger) or a corrupt quote — verify before relying on it."
            ),
        )

    last_completed_date = completed_df.index[-1].date()
    last_candle_iso = last_completed_date.isoformat()
    trading_day_gap = count_trading_days_between(market, last_completed_date, exch_today)

    if trading_day_gap > stale_after_days:
        freshness_status: FreshnessStatus = "stale"
        _add_issue(
            issues,
            details,
            f"stale_data_{trading_day_gap}_business_days_old",
            "warning",
            f"Latest completed candle ({last_candle_iso}) is {trading_day_gap} scheduled trading days old.",
        )
        validation_state: ValidationState = "STALE"
        validation_status: ValidationStatus = "warning"
    elif is_provisional:
        freshness_status = "delayed"
        validation_state = "WARNING" if issues else "VALID"
        validation_status = "warning" if issues else "valid"
    else:
        freshness_status = "historical"
        validation_state = "WARNING" if issues else "VALID"
        validation_status = "warning" if issues else "valid"

    return CandleValidationResult(
        symbol=symbol,
        completed_df=completed_df,
        provisional_df=provisional_df,
        is_provisional_candle=is_provisional,
        validation_status=validation_status,
        validation_state=validation_state,
        freshness_status=freshness_status,
        issues=issues,
        details=details,
        last_candle_at=last_candle_iso,
        has_price_jump_warning=has_jump,
    )


def validate_fundamentals(
    market: MarketCode,
    record: FundamentalRecord,
) -> tuple[FundamentalRecord, list[str], list[ValidationIssue]]:
    """
    Validate a FundamentalRecord for currency mismatches and negative/missing P/E.
    Never converts missing P/E into zero.
    """
    issues: list[str] = []
    details: list[ValidationIssue] = []
    expected_currency = get_exchange_session(market).currency

    if record.fetch_failed:
        _add_issue(
            issues,
            details,
            "fundamental_fetch_failed",
            "warning",
            "Fundamental quote request failed; P/E and market cap marked unavailable.",
        )

    if record.currency and record.currency.upper() != expected_currency:
        _add_issue(
            issues,
            details,
            f"currency_mismatch_expected_{expected_currency}_got_{record.currency}",
            "warning",
            f"Expected {expected_currency} fundamentals for {market} but received {record.currency}; price-scaled fields cleared.",
        )
        record = record.model_copy(
            update={
                "market_cap": None,
                "week52_high": None,
                "week52_low": None,
            }
        )

    pe = record.pe_ratio
    if pe is None:
        pe_status = "missing"
        _add_issue(
            issues,
            details,
            "missing_pe_ratio",
            "info",
            "Trailing P/E ratio is unavailable from the provider (never substituted with zero).",
        )
    elif pe <= 0:
        pe_status = "non_positive"
        _add_issue(
            issues,
            details,
            "non_positive_pe_ratio",
            "info",
            f"Trailing P/E ratio ({pe:.2f}) is non-positive; excluded from standard low-P/E screening.",
        )
    else:
        pe_status = "positive"

    updated = record.model_copy(update={"pe_status": pe_status})
    return updated, issues, details
