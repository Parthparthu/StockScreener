# Market Data Quality, Validation & Freshness

## Purpose
Ensures corrupt, stale, incomplete, or currency-mismatched data never silently enters technical indicators, screening filters, or downstream research.

## OHLCV Validation (`app/data/validator.py` — `validate_ohlcv`)
- **Inputs:** `symbol`, `market` (`NSE` | `NYSE`), raw OHLCV `DataFrame`, `now_utc`, `stale_after_days=5`, `price_jump_warn_pct=50.0`.
- **Checks Performed:**
  1. Missing or incomplete required columns (`Open`, `High`, `Low`, `Close`, `Volume`) → `rejected`.
  2. Chronological sorting (`out_of_order_timestamps` warning) and duplicate index deduplication (`duplicate_timestamps` warning).
  3. Non-finite / NaN row filtering (`missing_or_non_finite_ohlcv_rows`).
  4. Non-positive prices (`<= 0`) or negative volume (`< 0`) → `rejected`.
  5. OHLC consistency (`High >= Low`, `High >= max(Open, Close)`, `Low <= min(Open, Close)`) → `rejected` if latest bar or >10% of bars fail.
  6. **Incomplete Current-Day Session Handling:** When the exchange regular session is open and the latest bar matches today's exchange date, the bar is split into `provisional_df` (`is_provisional_candle=True`, `freshness_status="delayed"`) and excluded from completed-session indicators (`volume_ratio`, `RSI`, `SMA`, `EMA`, `ATR`).
  7. **Price Jump Check:** Single-day moves ≥ `50%` raise `unexpected_price_jump_or_split_check` (`warning`).
  8. **Staleness:** Completed bars older than `stale_after_days` business days are marked `freshness_status="stale"`.

## Fundamental Validation (`validate_fundamentals`)
- Missing `pe_ratio` remains `None` (`pe_status="missing"`) and is **never** converted to `0`.
- Non-positive `pe_ratio <= 0` is classified as `pe_status="non_positive"` and excluded from low-P/E screening by default.
- Currency mismatches (e.g., non-`INR` on `NSE`) clear currency-scaled fields (`market_cap`, `week52_high`, `week52_low`) and log an issue.

## Observability & Persistence (`app/data/coordinator.py`, `app/storage/db.py`, `app/api/routes_health.py`)
- `ScanCoordinator` enforces one active scan per market via `asyncio.Lock` and builds a `DataQualityReport` (`total_requested`, `successfully_validated`, `failed_symbols`, `missing_fundamentals`, `stale_symbols`, `rejected_symbols`, `provider_errors`, `duration_seconds`, `coverage_summary`).
- Scan reports are persisted in SQLite (`scan_runs` table) and exposed via `GET /api/health` and `GET /api/data-quality`.
- Tested in `tests/unit/test_validator.py`, `tests/unit/test_indicators.py`, `tests/unit/test_universe.py`, `tests/unit/test_schemas_and_filters.py`, and `tests/integration/test_data_pipeline.py`.
