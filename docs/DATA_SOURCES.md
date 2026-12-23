# Market Data Sources & Provider Architecture

> **Not Exchange-Authoritative:** Yahoo Finance data used in the prototype adapter is delayed/historical and comes from unofficial endpoints. Never treat it as live exchange-grade data.

## 1. Provider Interface (`app/data/provider.py`)
- **Problem solved:** Keeps business logic independent of any specific vendor so CSV/mock or future authorized data feeds can replace Yahoo Finance.
- **Inputs / Outputs:**
  - `fetch_batch_ohlcv(tickers, period="1y", interval="1d")` → `(dict[str, pd.DataFrame], list[str])`
  - `fetch_batch_fundamentals(tickers, sector_map)` → `(dict[str, FundamentalRecord], list[str])`
  - `fetch_latest_quotes(tickers)` → `(dict[str, QuoteRecord], list[str])` *(optional; delayed metadata explicit)*
  - `fetch_universe(market)` → optional contract (raises `NotImplementedError` by default; handled by `UniverseManager`)
  - `get_exchange_info(market)` → `ExchangeSessionInfo`
- **Exchange Session & Holiday Handling:**
  - **NSE:** `Asia/Kolkata`, `09:15–15:30`, currency `INR`, fixed annual holidays (`Jan 26`, `May 1`, `Aug 15`, `Oct 2`, `Dec 25`).
  - **NYSE:** `America/New_York`, `09:30–16:00`, currency `USD`, fixed annual holidays (`Jan 1`, `Jun 19`, `Jul 4`, `Dec 25`).
  - **Explicit Fallback Disclosure:** `calendar_source = "fallback_fixed_holidays"` — skips weekends and fixed annual holidays only. Exchange-specific lunar or ad-hoc closures are **not** automatically loaded, so the fallback note is surfaced in `DataQualityReport`.
- **Simple example:** On `2026-01-26` (India Republic Day), `is_trading_day("NSE", ...)` returns `False` and `last_completed_trading_session` steps back to Friday `2026-01-23`.

## 2. Yahoo Finance Prototype Adapter (`app/data/yahoo_provider.py`)
- **Problem solved:** Fetches ~252 daily OHLCV bars (`1y`) and trailing fundamentals with timeouts, bounded retries (`max_retries=2`), exponential backoff **with random jitter**, and isolated timezone cache (`cache/yf_tz_cache`).
- **Explicit Error Handling:** Distinguishes HTTP `429` (rate limit), `5xx` (server error), timeouts, and malformed JSON payloads cleanly without leaking tracebacks or retrying forever.
- **Caching:** Thread-safe in-memory fundamental cache (15-minute TTL) protected by a lock.
- **Limitations:** Delayed/historical only; `auto_adjust=True` relies on Yahoo's split/dividend adjustments without an independent corporate-action log.

## 3. Universe Sources (`app/data/universe.py`)
- **NSE Nifty 500:** 24h atomic file cache (`cache/nifty500.json`) → NSE India CSV → Wikipedia Nifty 500 → bundled 50-ticker fallback (`degraded=True`).
- **US S&P 500:** 24h atomic file cache (`cache/sp500.json`) → Wikipedia S&P 500 → GitHub datasets CSV → bundled 50-ticker fallback (`degraded=True`).
- **Survivorship Bias Disclosure:** Only current index constituents are loaded. Historical backtesting requires point-in-time constituent snapshots to avoid survivorship bias.

## 4. Legacy Files Status
- `static/`, `test_yf.py`, and unused Three.js entries in `frontend/package.json` are intentionally preserved untouched (see `docs/ARCHITECTURE.md`).
- Broker SDK `dhanhq` and unused `aiofiles` are intentionally omitted from `requirements.txt` (PAPER ONLY invariant).
