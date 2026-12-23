# Market Data Sources & Provider Architecture

## Purpose
Defines how StockScreener acquires ticker universes, daily OHLCV candles, and fundamental metrics through a provider-independent boundary (`app/data/provider.py`), preventing tight coupling to a single unofficial feed.

## Provider Interface (`app/data/provider.py`)
- **Abstract Base Class:** `MarketDataProvider`
- **Methods:**
  - `fetch_batch_ohlcv(tickers, period, interval)` → `(dict[str, pd.DataFrame], list[str])`
  - `fetch_batch_fundamentals(tickers, sector_map)` → `(dict[str, FundamentalRecord], list[str])`
  - `get_exchange_info(market)` → `ExchangeSessionInfo` (`NSE`: `Asia/Kolkata` 09:15–15:30 `INR`; `NYSE`: `America/New_York` 09:30–16:00 `USD`)

## Prototype Adapter (`app/data/yahoo_provider.py`)
- **Class:** `YahooFinanceProvider` (`provider_name = "yahoo_finance_unofficial"`, `is_exchange_authoritative = False`)
- **OHLCV:** Uses `yfinance.download(..., period="1y", interval="1d", auto_adjust=True)` with bounded retries, exponential backoff, request timeouts, and isolated `yf_tz_cache`.
- **Fundamentals:** Uses Yahoo Finance `v7/finance/quote` via `curl_cffi` Chrome session + HTML crumb extraction, backed by a thread-safe 15-minute TTL cache.
- **Explicit Limitations:** Unofficial endpoints may be delayed, incomplete intraday, or rate-limited (`429`). Corporate action adjustments (`auto_adjust=True`) rely on upstream Yahoo data without an exchange corporate-action audit log.

## Universe Sources (`app/data/universe.py`)
- **NSE Nifty 500:** 24h atomic file cache (`cache/nifty500.json`) → NSE India CSV → Wikipedia Nifty 500 → bundled 50-ticker fallback (`degraded=True`).
- **US S&P 500:** 24h atomic file cache (`cache/sp500.json`) → Wikipedia S&P 500 → GitHub datasets CSV → bundled 50-ticker fallback (`degraded=True`).
- **Survivorship Limitation:** Current constituent lists are used; historical backtests must disclose survivorship bias unless point-in-time constituent history is provided.
