"""
screener/fetcher.py
-------------------
Fetches stock data from Yahoo Finance via yfinance.

Strategy:
  1. Batch-download 30-day OHLCV history for up to BATCH_SIZE tickers at once
     (1 HTTP call per batch = very efficient for RSI + volume calculations).
  2. Fetch .info (P/E, market cap, sector, 52-week range) per ticker individually
     with a small inter-call delay to respect Yahoo Finance rate limits.
  3. Yield incremental progress and partial results back to the caller.

Rate-limit notes:
  - yfinance.download() batches are ~1 req per batch regardless of ticker count.
  - yfinance Ticker.info makes individual requests; we throttle at INFO_DELAY_S seconds.
  - Recommended: BATCH_SIZE=50, INFO_DELAY_S=0.2  →  500 tickers ≈ 100s for info.
"""

from __future__ import annotations

import asyncio
import logging
import math
from typing import AsyncGenerator, Callable

import pandas as pd
import requests
import yfinance as yf

from screener.rsi import compute_rsi

logger = logging.getLogger(__name__)

# Create a shared session with a standard browser User-Agent to prevent block pages
_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
})


BATCH_SIZE = 50          # Tickers per yfinance.download() call
INFO_DELAY_S = 0.75      # Seconds between Ticker.info calls (increased to prevent 429 bans)
HISTORY_PERIOD = "35d"   # Need 30d volume avg + 14d RSI → 35d buffer
VOLUME_AVG_DAYS = 20     # Days for volume average


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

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

    # Flatten MultiIndex columns if present (yfinance batch download format)
    if isinstance(hist_df.columns, pd.MultiIndex):
        hist_df = hist_df.xs(ticker, axis=1, level=1, drop_level=True)

    close = hist_df.get("Close")
    volume = hist_df.get("Volume")

    if close is None or volume is None:
        return None

    close = close.dropna()
    volume = volume.dropna()

    if len(close) < 16:  # Need at least 15 closes for RSI period 14
        return None

    # Current (most recent) values
    current_price = _safe_float(close.iloc[-1])
    if current_price is None or current_price <= 0:
        return None

    # Day change %
    prev_close = _safe_float(close.iloc[-2]) if len(close) >= 2 else None
    day_change_pct = (
        round((current_price - prev_close) / prev_close * 100, 2)
        if prev_close and prev_close != 0
        else None
    )

    # Volume ratio: today / 20-day average (excluding today)
    today_volume = _safe_float(volume.iloc[-1])
    past_volumes = volume.iloc[-(VOLUME_AVG_DAYS + 1):-1]
    if len(past_volumes) >= 5 and today_volume:
        avg_volume = past_volumes.mean()
        volume_ratio = round(today_volume / avg_volume, 2) if avg_volume > 0 else None
    else:
        volume_ratio = None

    # RSI
    rsi = compute_rsi(close)

    return {
        "price": round(current_price, 2),
        "day_change_pct": day_change_pct,
        "volume_ratio": volume_ratio,
        "rsi": rsi,
    }


def _fetch_ticker_info(ticker: str) -> dict:
    """
    Fetch P/E ratio, market cap, sector, 52-week high/low from yfinance Ticker.info.
    Returns a dict with None for any unavailable fields.
    """
    result = {
        "pe_ratio": None,
        "market_cap": None,
        "sector": None,
        "week52_high": None,
        "week52_low": None,
    }
    try:
        info = yf.Ticker(ticker, session=_SESSION).info
        result["pe_ratio"] = _safe_float(info.get("trailingPE"))
        result["market_cap"] = _safe_int(info.get("marketCap"))
        result["sector"] = info.get("sector") or info.get("sectorDisp") or "N/A"
        result["week52_high"] = _safe_float(info.get("fiftyTwoWeekHigh"))
        result["week52_low"] = _safe_float(info.get("fiftyTwoWeekLow"))
    except Exception as exc:
        logger.debug("Info fetch failed for %s: %s", ticker, exc)
    return result


# ---------------------------------------------------------------------------
# Public scan API
# ---------------------------------------------------------------------------

async def scan_universe(
    tickers: list[str],
    filters: dict,
    progress_callback: Callable[[float, int, int], None] | None = None,
) -> AsyncGenerator[list[dict], None]:
    """
    Async generator that scans the ticker universe in batches.

    Yields a list of stock data dicts as each batch completes.
    Each dict contains: ticker, price, day_change_pct, volume_ratio, rsi,
    pe_ratio, market_cap, sector, week52_high, week52_low.

    Args:
        tickers: Full list of ticker symbols.
        filters: Dict with keys pe_max, volume_min, rsi_min (used for early
                 discard of history-only failures, not final filtering).
        progress_callback: Called with (fraction, scanned, total) after each batch.
    """
    total = len(tickers)
    scanned = 0
    loop = asyncio.get_event_loop()

    batches = [tickers[i : i + BATCH_SIZE] for i in range(0, total, BATCH_SIZE)]

    for batch in batches:
        batch_results: list[dict] = []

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
                    session=_SESSION,
                ),
            )
        except Exception as exc:
            logger.warning("Batch history download failed: %s", exc)
            raw_hist = None

        # ---- Step 2: Per-ticker info + metric computation ----
        for ticker in batch:
            await asyncio.sleep(0)  # yield to event loop between tickers

            # Extract history for this ticker
            try:
                if raw_hist is not None and not raw_hist.empty:
                    if isinstance(raw_hist.columns, pd.MultiIndex):
                        if ticker in raw_hist.columns.get_level_values(1):
                            ticker_hist = raw_hist.xs(ticker, axis=1, level=1)
                        else:
                            ticker_hist = pd.DataFrame()
                    else:
                        # Single-ticker download (no MultiIndex)
                        ticker_hist = raw_hist
                else:
                    ticker_hist = pd.DataFrame()
            except Exception:
                ticker_hist = pd.DataFrame()

            metrics = None
            if not ticker_hist.empty:
                try:
                    metrics = _compute_metrics_from_history(ticker, ticker_hist)
                except Exception as exc:
                    logger.debug("Metrics compute failed for %s: %s", ticker, exc)

            if metrics is None:
                scanned += 1
                continue  # Skip tickers with no usable history

            # Fetch .info in executor with throttle delay
            info = await loop.run_in_executor(
                None, lambda t=ticker: _fetch_ticker_info(t)
            )
            await asyncio.sleep(INFO_DELAY_S)

            stock_data = {
                "ticker": ticker,
                **metrics,
                **info,
            }
            batch_results.append(stock_data)
            scanned += 1

        if progress_callback:
            progress_callback(scanned / total, scanned, total)

        if batch_results:
            yield batch_results

    logger.info("Scan complete: %d / %d tickers processed", scanned, total)
