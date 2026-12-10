"""
screener/fetcher.py
-------------------
Fetches stock data from Yahoo Finance via yfinance + batch v7 quote endpoint.

Strategy:
  1. Batch-download 35-day OHLCV history for up to BATCH_SIZE tickers at once
     via yfinance.download().
  2. Batch-fetch P/E, market cap, and 52-week high/low for all BATCH_SIZE tickers
     in one HTTP call via Yahoo Finance's v7/finance/quote endpoint using a
     curl_cffi Chrome-impersonated session and an HTML-derived crumb (avoiding
     /v1/test/getcrumb 429 rate-limits).
  3. Look up sector from the cached NSE/S&P 500 universe sector map.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
import threading
import time
from typing import AsyncGenerator, Callable

from curl_cffi import requests as c_requests
import pandas as pd
import yfinance as yf

from screener.rsi import compute_rsi
from screener.universe import get_sector_map

logger = logging.getLogger(__name__)

BATCH_SIZE = 50          # Tickers per batch call
INFO_CACHE_TTL_S = 900   # Cache fundamentals for 15 minutes
HISTORY_PERIOD = "35d"   # Need 20d volume avg + 14d RSI → 35d buffer
VOLUME_AVG_DAYS = 20     # Days for volume average

# In-memory fundamentals cache: ticker -> (fetched_timestamp, info_dict)
_INFO_CACHE: dict[str, tuple[float, dict]] = {}

_QUOTE_LOCK = threading.Lock()
_QUOTE_SESSION: c_requests.Session | None = None
_QUOTE_CRUMB: str | None = None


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


def _refresh_crumb_locked() -> tuple[c_requests.Session, str]:
    """Obtain a Chrome-impersonated session and crumb from a Yahoo quote page."""
    global _QUOTE_SESSION, _QUOTE_CRUMB
    session = c_requests.Session(impersonate="chrome")
    resp = session.get("https://finance.yahoo.com/quote/AAPL/", timeout=20)
    resp.raise_for_status()
    match = re.search(r'"crumb":"([^"]+)"', resp.text)
    if not match:
        raise RuntimeError("Could not extract Yahoo Finance crumb from quote page")
    crumb = match.group(1).encode("utf-8").decode("unicode_escape")
    _QUOTE_SESSION = session
    _QUOTE_CRUMB = crumb
    logger.info("Refreshed Yahoo Finance batch quote crumb")
    return session, crumb


def _fetch_batch_quotes(tickers: list[str]) -> dict[str, dict]:
    """
    Fetch trailingPE, marketCap, fiftyTwoWeekHigh, fiftyTwoWeekLow for a batch
    of tickers in a single v7/finance/quote request.
    """
    if not tickers:
        return {}

    now = time.time()
    results: dict[str, dict] = {}
    missing: list[str] = []

    for t in tickers:
        cached = _INFO_CACHE.get(t)
        if cached is not None and (now - cached[0]) < INFO_CACHE_TTL_S:
            results[t] = cached[1]
        else:
            missing.append(t)

    if not missing:
        return results

    sector_map = get_sector_map()

    with _QUOTE_LOCK:
        global _QUOTE_SESSION, _QUOTE_CRUMB
        try:
            if _QUOTE_SESSION is None or _QUOTE_CRUMB is None:
                _refresh_crumb_locked()

            assert _QUOTE_SESSION is not None and _QUOTE_CRUMB is not None
            resp = _QUOTE_SESSION.get(
                "https://query2.finance.yahoo.com/v7/finance/quote",
                params={"symbols": ",".join(missing), "crumb": _QUOTE_CRUMB},
                timeout=20,
            )
            if resp.status_code == 401:
                _refresh_crumb_locked()
                resp = _QUOTE_SESSION.get(
                    "https://query2.finance.yahoo.com/v7/finance/quote",
                    params={"symbols": ",".join(missing), "crumb": _QUOTE_CRUMB},
                    timeout=20,
                )
            resp.raise_for_status()
            payload = resp.json()
            quotes = payload.get("quoteResponse", {}).get("result", [])

            for item in quotes:
                sym = item.get("symbol")
                if not sym:
                    continue
                info = {
                    "pe_ratio": _safe_float(item.get("trailingPE")),
                    "market_cap": _safe_int(item.get("marketCap")),
                    "sector": (
                        item.get("sector")
                        or item.get("sectorDisp")
                        or sector_map.get(sym)
                        or "N/A"
                    ),
                    "week52_high": _safe_float(item.get("fiftyTwoWeekHigh")),
                    "week52_low": _safe_float(item.get("fiftyTwoWeekLow")),
                }
                _INFO_CACHE[sym] = (now, info)
                results[sym] = info
        except Exception as exc:
            logger.warning("Batch quote fetch failed for %d tickers: %s", len(missing), exc)

    # Fill any unreturned symbols safely
    for t in missing:
        if t not in results:
            results[t] = {
                "pe_ratio": None,
                "market_cap": None,
                "sector": sector_map.get(t, "N/A"),
                "week52_high": None,
                "week52_low": None,
            }

    return results


def _compute_metrics_from_history(
    ticker: str,
    hist_df: pd.DataFrame,
) -> dict | None:
    """
    Given a slice of the combined history DataFrame for one ticker,
    compute: price, day_change_pct, volume_ratio, rsi.
    Returns None if data is too thin.
    """
    if hist_df is None or hist_df.empty:
        return None

    if isinstance(hist_df.columns, pd.MultiIndex):
        if ticker in hist_df.columns.get_level_values(0):
            hist_df = hist_df.xs(ticker, axis=1, level=0, drop_level=True)
        elif ticker in hist_df.columns.get_level_values(1):
            hist_df = hist_df.xs(ticker, axis=1, level=1, drop_level=True)
        else:
            hist_df = hist_df.droplevel(1, axis=1)

    close = hist_df.get("Close")
    volume = hist_df.get("Volume")

    if close is None or volume is None:
        return None

    close = close.dropna()
    volume = volume.dropna()

    if len(close) < 16:  # Need at least 15 closes for RSI period 14
        return None

    current_price = _safe_float(close.iloc[-1])
    if current_price is None or current_price <= 0:
        return None

    prev_close = _safe_float(close.iloc[-2]) if len(close) >= 2 else None
    day_change_pct = (
        round((current_price - prev_close) / prev_close * 100, 2)
        if prev_close and prev_close != 0
        else None
    )

    today_volume = _safe_float(volume.iloc[-1])
    past_volumes = volume.iloc[-(VOLUME_AVG_DAYS + 1):-1]
    if len(past_volumes) >= 5 and today_volume:
        avg_volume = past_volumes.mean()
        volume_ratio = round(today_volume / avg_volume, 2) if avg_volume > 0 else None
    else:
        volume_ratio = None

    rsi = compute_rsi(close)

    return {
        "price": round(current_price, 2),
        "day_change_pct": day_change_pct,
        "volume_ratio": volume_ratio,
        "rsi": rsi,
    }


def _extract_ticker_history(raw_hist: pd.DataFrame | None, ticker: str) -> pd.DataFrame:
    """Extract a single ticker's OHLCV DataFrame from a yfinance download result."""
    if raw_hist is None or raw_hist.empty:
        return pd.DataFrame()
    if isinstance(raw_hist.columns, pd.MultiIndex):
        if ticker in raw_hist.columns.get_level_values(0):
            return raw_hist.xs(ticker, axis=1, level=0)
        if ticker in raw_hist.columns.get_level_values(1):
            return raw_hist.xs(ticker, axis=1, level=1)
        return pd.DataFrame()
    return raw_hist


async def scan_universe(
    tickers: list[str],
    filters: dict,
    progress_callback: Callable[[float, int, int], None] | None = None,
) -> AsyncGenerator[tuple[list[dict], int], None]:
    """
    Async generator that scans the ticker universe in batches.

    Yields (batch_results, total_processed_so_far) as each batch completes.
    Each stock dict contains: ticker, price, day_change_pct, volume_ratio, rsi,
    pe_ratio, market_cap, sector, week52_high, week52_low.
    """
    total = len(tickers)
    if total == 0:
        return

    scanned = 0
    loop = asyncio.get_running_loop()

    batches = [tickers[i : i + BATCH_SIZE] for i in range(0, total, BATCH_SIZE)]

    for batch in batches:
        # ---- Step 1: Batch-download OHLCV history ----
        try:
            raw_hist = await loop.run_in_executor(
                None,
                lambda b=batch: yf.download(
                    b,
                    period=HISTORY_PERIOD,
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=True,
                    progress=False,
                    threads=True,
                ),
            )
        except Exception as exc:
            logger.warning("Batch history download failed: %s", exc)
            raw_hist = None

        # ---- Step 2: Compute technical metrics for each ticker in batch ----
        candidates: list[tuple[str, dict]] = []
        for ticker in batch:
            ticker_hist = _extract_ticker_history(raw_hist, ticker)
            metrics = None
            if not ticker_hist.empty:
                try:
                    metrics = _compute_metrics_from_history(ticker, ticker_hist)
                except Exception as exc:
                    logger.debug("Metrics compute failed for %s: %s", ticker, exc)

            if metrics is not None:
                candidates.append((ticker, metrics))

        # ---- Step 3: Batch-fetch fundamentals in 1 HTTP call ----
        candidate_tickers = [t for t, _ in candidates]
        quote_map = await loop.run_in_executor(
            None, _fetch_batch_quotes, candidate_tickers
        )

        batch_results = [
            {"ticker": ticker, **metrics, **quote_map.get(ticker, {})}
            for ticker, metrics in candidates
        ]
        scanned += len(batch)

        if progress_callback:
            progress_callback(scanned / total, scanned, total)

        yield batch_results, scanned

    logger.info("Scan complete: %d / %d tickers processed", scanned, total)
