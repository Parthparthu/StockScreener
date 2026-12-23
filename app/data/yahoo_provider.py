"""
app/data/yahoo_provider.py
--------------------------
Prototype market-data adapter backed by yfinance and Yahoo Finance's v7 quote
endpoint via curl_cffi.

IMPORTANT LIMITATIONS:
  - Uses unofficial Yahoo Finance endpoints; NOT exchange-authoritative.
  - Daily OHLCV and v7 quote data may be delayed, rate-limited, or missing.
  - `auto_adjust=True` applies Yahoo's split/dividend adjustments without an
    independent corporate-action audit log.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import random
import re
import threading
import time

from curl_cffi import requests as c_requests
import pandas as pd
import yfinance as yf

from app.api.schemas import FundamentalRecord, QuoteRecord
from app.data.provider import MarketDataProvider

logger = logging.getLogger(__name__)


def _safe_float(val) -> float | None:
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _safe_int(val) -> int | None:
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


class _NonRetryableProviderError(Exception):
    """Permanent provider failure (HTTP 4xx except 429, or malformed response)."""


def _sleep_with_jitter(base_s: float, attempt: int, max_delay_s: float = 10.0) -> float:
    """Exponential backoff with bounded random jitter and a hard maximum sleep cap."""
    delay = base_s * (2**attempt)
    jitter = random.uniform(0.0, delay * 0.5)
    sleep_s = min(delay + jitter, max_delay_s)
    time.sleep(sleep_s)
    return sleep_s


class YahooFinanceProvider(MarketDataProvider):
    """Prototype Yahoo Finance provider with bounded retries, jitter, and caching."""

    provider_name = "yahoo_finance_unofficial"
    is_exchange_authoritative = False
    limitations = (
        "Unofficial Yahoo Finance data (yfinance + v7/finance/quote). "
        "Delayed/historical; subject to rate limits and corporate-action adjustment quirks. "
        "Not exchange-authoritative."
    )

    def __init__(
        self,
        *,
        cache_dir: Path | None = None,
        request_timeout_s: float = 20.0,
        max_retries: int = 2,
        retry_backoff_s: float = 1.0,
        max_retry_delay_s: float = 10.0,
        info_cache_ttl_s: int = 900,
    ):
        self.request_timeout_s = request_timeout_s
        self.max_retries = max_retries
        self.retry_backoff_s = retry_backoff_s
        self.max_retry_delay_s = max_retry_delay_s
        self.info_cache_ttl_s = info_cache_ttl_s

        if cache_dir is not None:
            tz_dir = cache_dir / "yf_tz_cache"
            tz_dir.mkdir(parents=True, exist_ok=True)
            if hasattr(yf, "set_tz_cache_location"):
                yf.set_tz_cache_location(str(tz_dir))

        self._cache_lock = threading.Lock()
        self._info_cache: dict[str, tuple[float, FundamentalRecord]] = {}
        self._quote_lock = threading.Lock()
        self._quote_session: c_requests.Session | None = None
        self._quote_crumb: str | None = None

    def _refresh_crumb_locked(self) -> tuple[c_requests.Session, str]:
        session = c_requests.Session(impersonate="chrome")
        resp = session.get(
            "https://finance.yahoo.com/quote/AAPL/",
            timeout=self.request_timeout_s,
        )
        if resp.status_code == 429:
            raise RuntimeError("HTTP 429 rate limited during crumb refresh")
        if resp.status_code >= 500:
            raise RuntimeError(f"HTTP {resp.status_code} server error during crumb refresh")
        if 400 <= resp.status_code < 500:
            raise _NonRetryableProviderError(
                f"HTTP {resp.status_code} client error during crumb refresh"
            )
        resp.raise_for_status()
        match = re.search(r'"crumb":"([^"]+)"', resp.text)
        if not match:
            raise RuntimeError("Could not extract Yahoo Finance crumb from quote page")
        crumb = match.group(1).encode("utf-8").decode("unicode_escape")
        self._quote_session = session
        self._quote_crumb = crumb
        logger.info("Refreshed Yahoo Finance batch quote crumb")
        return session, crumb

    def _fetch_v7_quotes_raw(self, symbols: list[str]) -> tuple[list[dict], list[str]]:
        """Execute bounded v7/finance/quote fetch with jittered backoff."""
        errors: list[str] = []
        with self._quote_lock:
            for attempt in range(self.max_retries + 1):
                try:
                    if self._quote_session is None or self._quote_crumb is None:
                        self._refresh_crumb_locked()

                    assert self._quote_session is not None and self._quote_crumb is not None
                    resp = self._quote_session.get(
                        "https://query2.finance.yahoo.com/v7/finance/quote",
                        params={"symbols": ",".join(symbols), "crumb": self._quote_crumb},
                        timeout=self.request_timeout_s,
                    )
                    if resp.status_code == 401:
                        self._refresh_crumb_locked()
                        resp = self._quote_session.get(
                            "https://query2.finance.yahoo.com/v7/finance/quote",
                            params={"symbols": ",".join(symbols), "crumb": self._quote_crumb},
                            timeout=self.request_timeout_s,
                        )
                        if resp.status_code == 401:
                            raise _NonRetryableProviderError(
                                "HTTP 401 unauthorized after crumb refresh"
                            )
                    if resp.status_code == 429:
                        raise RuntimeError("HTTP 429 rate limited by provider")
                    if resp.status_code >= 500:
                        raise RuntimeError(f"HTTP {resp.status_code} server error from provider")
                    if 400 <= resp.status_code < 500:
                        raise _NonRetryableProviderError(
                            f"HTTP {resp.status_code} client error from provider"
                        )
                    resp.raise_for_status()

                    try:
                        payload = resp.json()
                    except (ValueError, TypeError) as exc:
                        raise _NonRetryableProviderError(
                            "Malformed quote response JSON"
                        ) from exc
                    if not isinstance(payload, dict) or "quoteResponse" not in payload:
                        raise _NonRetryableProviderError("Malformed quote response payload")
                    quote_resp = payload["quoteResponse"]
                    if not isinstance(quote_resp, dict):
                        raise _NonRetryableProviderError("Malformed quoteResponse object")
                    result = quote_resp.get("result", [])
                    if not isinstance(result, list):
                        raise _NonRetryableProviderError("Malformed quote response result list")
                    return result, []
                except _NonRetryableProviderError as exc:
                    msg = f"Quote batch attempt {attempt + 1} failed (non-retryable): {exc}"
                    logger.warning("%s", msg)
                    errors.append(msg)
                    break
                except Exception as exc:
                    err_label = (
                        str(exc)
                        if isinstance(exc, RuntimeError)
                        else type(exc).__name__
                    )
                    msg = f"Quote batch attempt {attempt + 1} failed: {err_label}"
                    logger.warning("%s", msg)
                    if attempt < self.max_retries:
                        _sleep_with_jitter(
                            self.retry_backoff_s, attempt, self.max_retry_delay_s
                        )
                    else:
                        errors.append(msg)
        return [], errors

    def fetch_batch_ohlcv(
        self,
        tickers: list[str],
        period: str = "1y",
        interval: str = "1d",
    ) -> tuple[dict[str, pd.DataFrame], list[str]]:
        if not tickers:
            return {}, []

        errors: list[str] = []
        raw_hist: pd.DataFrame | None = None

        for attempt in range(self.max_retries + 1):
            try:
                raw_hist = yf.download(
                    tickers,
                    period=period,
                    interval=interval,
                    group_by="ticker",
                    auto_adjust=True,
                    progress=False,
                    threads=True,
                    timeout=self.request_timeout_s,
                )
                break
            except (_NonRetryableProviderError, ValueError, TypeError, KeyError) as exc:
                msg = f"OHLCV batch attempt {attempt + 1} failed (non-retryable): {type(exc).__name__}"
                logger.warning("%s", msg)
                errors.append(msg)
                break
            except Exception as exc:
                msg = f"OHLCV batch attempt {attempt + 1} failed: {type(exc).__name__}"
                logger.warning("%s", msg)
                if attempt < self.max_retries:
                    _sleep_with_jitter(
                        self.retry_backoff_s, attempt, self.max_retry_delay_s
                    )
                else:
                    errors.append(msg)

        out: dict[str, pd.DataFrame] = {}
        if raw_hist is None or raw_hist.empty:
            return out, errors

        if isinstance(raw_hist.columns, pd.MultiIndex):
            lvl0 = set(raw_hist.columns.get_level_values(0))
            lvl1 = set(raw_hist.columns.get_level_values(1))
            for t in tickers:
                if t in lvl0:
                    out[t] = raw_hist.xs(t, axis=1, level=0).dropna(how="all")
                elif t in lvl1:
                    out[t] = raw_hist.xs(t, axis=1, level=1).dropna(how="all")
        elif len(tickers) == 1:
            out[tickers[0]] = raw_hist.dropna(how="all")

        return out, errors

    def fetch_latest_quotes(
        self,
        tickers: list[str],
    ) -> tuple[dict[str, QuoteRecord], list[str]]:
        if not tickers:
            return {}, []

        now_dt = datetime.now(timezone.utc)
        quotes, errors = self._fetch_v7_quotes_raw(tickers)
        out: dict[str, QuoteRecord] = {}

        for item in quotes:
            if not isinstance(item, dict):
                continue
            sym = item.get("symbol")
            if not sym:
                continue
            ts = item.get("regularMarketTime")
            quote_ts = (
                datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
                if isinstance(ts, (int, float)) and math.isfinite(ts)
                else None
            )
            out[sym] = QuoteRecord(
                symbol=sym,
                provider=self.provider_name,
                retrieved_at=now_dt,
                price=_safe_float(item.get("regularMarketPrice")),
                volume=_safe_int(item.get("regularMarketVolume")),
                currency=item.get("currency"),
                exchange=item.get("exchange"),
                quote_timestamp=quote_ts,
                is_delayed=True,
                fetch_failed=False,
            )

        for t in tickers:
            if t not in out:
                out[t] = QuoteRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    fetch_failed=bool(errors),
                    error_reason=errors[-1] if errors else "symbol_not_returned_by_provider",
                )

        return out, errors

    def fetch_batch_fundamentals(
        self,
        tickers: list[str],
        sector_map: dict[str, str],
    ) -> tuple[dict[str, FundamentalRecord], list[str]]:
        if not tickers:
            return {}, []

        now = time.time()
        now_dt = datetime.now(timezone.utc)
        results: dict[str, FundamentalRecord] = {}
        missing: list[str] = []

        with self._cache_lock:
            for t in tickers:
                cached = self._info_cache.get(t)
                if cached is not None and (now - cached[0]) < self.info_cache_ttl_s:
                    results[t] = cached[1]
                else:
                    missing.append(t)

        if not missing:
            return results, []

        quotes, errors = self._fetch_v7_quotes_raw(missing)
        fetched_records: dict[str, FundamentalRecord] = {}

        for item in quotes:
            if not isinstance(item, dict):
                continue
            sym = item.get("symbol")
            if not sym:
                continue
            pe_val = _safe_float(item.get("trailingPE"))
            pe_status = (
                "missing"
                if pe_val is None
                else ("non_positive" if pe_val <= 0 else "positive")
            )
            fetched_records[sym] = FundamentalRecord(
                symbol=sym,
                provider=self.provider_name,
                retrieved_at=now_dt,
                pe_ratio=pe_val,
                pe_status=pe_status,
                market_cap=_safe_int(item.get("marketCap")),
                week52_high=_safe_float(item.get("fiftyTwoWeekHigh")),
                week52_low=_safe_float(item.get("fiftyTwoWeekLow")),
                sector=(
                    item.get("sector")
                    or item.get("sectorDisp")
                    or sector_map.get(sym)
                    or "N/A"
                ),
                currency=item.get("currency"),
                exchange=item.get("exchange"),
                fetch_failed=False,
            )

        if fetched_records:
            with self._cache_lock:
                for sym, rec in fetched_records.items():
                    self._info_cache[sym] = (now, rec)
            results.update(fetched_records)

        for t in missing:
            if t not in results:
                results[t] = FundamentalRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=None,
                    pe_status="missing",
                    sector=sector_map.get(t, "N/A"),
                    fetch_failed=bool(errors),
                    error_reason=errors[-1] if errors else "symbol_not_returned_by_provider",
                )

        return results, errors
