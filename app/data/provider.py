"""
app/data/provider.py
--------------------
Provider-independent market data interface and exchange trading-session helpers.

Note on exchange holidays:
  No paid/official exchange calendar feed is bundled. The fallback calendar
  excludes weekends and a minimal set of fixed annual holidays only, and
  explicitly discloses this limitation via `calendar_source` and `calendar_note`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from app.api.schemas import FundamentalRecord, MarketCode, QuoteRecord


FALLBACK_CALENDAR_SOURCE = "fallback_fixed_holidays"
FALLBACK_CALENDAR_NOTE = (
    "Fallback calendar: skips weekends and fixed annual holidays only. "
    "Exchange-specific lunar/ad-hoc closures are not automatically loaded."
)


@dataclass(frozen=True)
class ExchangeSessionInfo:
    """Trading session metadata for a supported equity market."""

    market: MarketCode
    exchange_name: str
    timezone_name: str
    currency: str
    open_time: time
    close_time: time
    fixed_holidays_month_day: frozenset[tuple[int, int]] = frozenset()
    trading_weekdays: tuple[int, ...] = (0, 1, 2, 3, 4)  # Mon=0..Fri=4
    calendar_source: str = FALLBACK_CALENDAR_SOURCE
    calendar_note: str = FALLBACK_CALENDAR_NOTE


# Conservative, universally fixed annual exchange closures only.
# Unverified movable/lunar holidays are intentionally NOT guessed.
EXCHANGE_SESSIONS: dict[MarketCode, ExchangeSessionInfo] = {
    "NSE": ExchangeSessionInfo(
        market="NSE",
        exchange_name="NSE",
        timezone_name="Asia/Kolkata",
        currency="INR",
        open_time=time(9, 15),
        close_time=time(15, 30),
        fixed_holidays_month_day=frozenset(
            {
                (1, 26),   # Republic Day
                (5, 1),    # Maharashtra Day
                (8, 15),   # Independence Day
                (10, 2),   # Gandhi Jayanti
                (12, 25),  # Christmas
            }
        ),
    ),
    "NYSE": ExchangeSessionInfo(
        market="NYSE",
        exchange_name="NYSE/NASDAQ",
        timezone_name="America/New_York",
        currency="USD",
        open_time=time(9, 30),
        close_time=time(16, 0),
        fixed_holidays_month_day=frozenset(
            {
                (1, 1),    # New Year's Day
                (6, 19),   # Juneteenth
                (7, 4),    # Independence Day
                (12, 25),  # Christmas Day
            }
        ),
    ),
}


def get_exchange_session(market: MarketCode) -> ExchangeSessionInfo:
    """Return exchange session configuration for NSE or NYSE."""
    return EXCHANGE_SESSIONS[market]


def is_trading_day(market: MarketCode, target_date: date) -> bool:
    """Return True if `target_date` is a scheduled weekday non-holiday session."""
    session = get_exchange_session(market)
    if target_date.weekday() not in session.trading_weekdays:
        return False
    return (target_date.month, target_date.day) not in session.fixed_holidays_month_day


def is_session_currently_open(
    market: MarketCode,
    now_utc: datetime | None = None,
) -> bool:
    """Return True if the exchange regular trading session is currently active."""
    session = get_exchange_session(market)
    now_utc = now_utc or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_dt = now_utc.astimezone(ZoneInfo(session.timezone_name))
    if not is_trading_day(market, local_dt.date()):
        return False
    local_t = local_dt.time()
    return session.open_time <= local_t < session.close_time


def current_exchange_date(
    market: MarketCode,
    now_utc: datetime | None = None,
) -> date:
    """Return today's calendar date in the exchange's local timezone."""
    session = get_exchange_session(market)
    now_utc = now_utc or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(ZoneInfo(session.timezone_name)).date()


def count_trading_days_between(market: MarketCode, start_date: date, end_date: date) -> int:
    """Count scheduled trading sessions strictly after `start_date` up to `end_date`."""
    if end_date <= start_date:
        return 0
    count = 0
    cursor = start_date + timedelta(days=1)
    while cursor <= end_date:
        if is_trading_day(market, cursor):
            count += 1
        cursor += timedelta(days=1)
    return count


def last_completed_trading_session(
    market: MarketCode,
    now_utc: datetime | None = None,
) -> tuple[date, str]:
    """
    Estimate the most recent completed trading session date under the fallback
    calendar, returning (session_date, calendar_note).
    """
    session = get_exchange_session(market)
    now_utc = now_utc or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_dt = now_utc.astimezone(ZoneInfo(session.timezone_name))
    cursor = local_dt.date()

    # If today is a trading day and the session hasn't closed yet, step back one day.
    if is_trading_day(market, cursor) and local_dt.time() < session.close_time:
        cursor -= timedelta(days=1)

    while not is_trading_day(market, cursor):
        cursor -= timedelta(days=1)

    return cursor, session.calendar_note


class MarketDataProvider(ABC):
    """Abstract market data provider interface (extensible to CSV/mock providers)."""

    provider_name: str
    is_exchange_authoritative: bool = False
    limitations: str = ""

    @abstractmethod
    def fetch_batch_ohlcv(
        self,
        tickers: list[str],
        period: str = "1y",
        interval: str = "1d",
    ) -> tuple[dict[str, pd.DataFrame], list[str]]:
        """
        Fetch OHLCV history for a batch of tickers.
        Returns (ticker_to_df, provider_error_messages).
        """

    @abstractmethod
    def fetch_batch_fundamentals(
        self,
        tickers: list[str],
        sector_map: dict[str, str],
    ) -> tuple[dict[str, FundamentalRecord], list[str]]:
        """
        Fetch fundamental metrics for a batch of tickers.
        Returns (ticker_to_fundamental_record, provider_error_messages).
        """

    def fetch_latest_quotes(
        self,
        tickers: list[str],
    ) -> tuple[dict[str, QuoteRecord], list[str]]:
        """
        Optional contract: fetch latest available quote snapshot for tickers.
        Default returns unavailable placeholders for providers that only supply OHLCV.
        """
        now_dt = datetime.now(timezone.utc)
        return (
            {
                t: QuoteRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    fetch_failed=True,
                    error_reason="latest_quote_not_supported_by_provider",
                )
                for t in tickers
            },
            [],
        )

    def fetch_universe(self, market: MarketCode) -> tuple[list[str], str]:
        """
        Optional contract: return (tickers, source_description) if the provider
        directly serves universe membership. By default universe loading is handled
        by UniverseManager.
        """
        raise NotImplementedError(
            f"{self.provider_name} does not supply constituent universes directly."
        )

    def get_exchange_info(self, market: MarketCode) -> ExchangeSessionInfo:
        """Return trading-session, holiday-calendar, and currency metadata."""
        return get_exchange_session(market)
