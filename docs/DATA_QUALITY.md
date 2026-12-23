# Market Data Quality, Validation & Freshness

## Purpose
Ensures corrupt, stale, incomplete, or currency-mismatched data never silently enters indicators, screening, or future strategy/backtesting modules.

## Explicit Validation States (`app/api/schemas.py` & `app/data/validator.py`)
Every OHLCV series receives both a backward-compatible `validation_status` (`valid` | `warning` | `rejected`) and an explicit `validation_state`:

| State | Meaning | Included in Screening? |
|---|---|---|
| `VALID` | All OHLCV checks passed cleanly | Yes |
| `WARNING` | Usable series with non-fatal note (sorted/deduped timestamps, price-jump corporate-action warning, provisional intraday bar excluded) | Yes (flagged) |
| `STALE` | Latest completed candle older than `stale_after_days` scheduled trading days | Flagged as stale |
| `INSUFFICIENT_HISTORY` | Fewer than 16 completed daily candles available | No (`rejected`) |
| `INVALID` | Empty/missing columns, non-positive price, negative volume, or corrupt latest OHLC bar | No (`rejected`) |

Each finding is returned as a structured `ValidationIssue(code, severity, message)` with a plain-English explanation.

## OHLCV Validation Checks
1. **Missing/incomplete columns:** Rejects if any of `Open`, `High`, `Low`, `Close`, `Volume` is missing (`INVALID`).
2. **Timestamp ordering & duplicates:** Sorts out-of-order dates and keeps latest row on duplicates (`WARNING`).
3. **NaN / non-finite rows:** Removes non-finite rows and records how many were dropped (`WARNING`, or `INVALID` if none remain).
4. **Non-positive prices / negative volume:** Immediately rejects (`INVALID`).
5. **OHLC consistency:** Rejects if the latest bar or >10% of bars violate `High >= Low`, `High >= max(Open, Close)`, `Low <= min(Open, Close)`.
6. **Incomplete current-day candle rule:** When the exchange regular session is open and the newest candle matches today's exchange date, it is moved into `provisional_df` (`is_provisional_candle=True`, `freshness_status="delayed"`) and excluded from completed-day metrics.
7. **Abnormal price jumps (≥ 50%):** Raises a `WARNING` advising manual check — never blindly deletes potential legitimate splits, bonuses, or demergers.
8. **Staleness:** Measured using `count_trading_days_between()` with the exchange fallback calendar.

## Volume Ratio Rule (Approved Milestone 1 Default)
`Volume Ratio = Last Completed Daily Candle Volume / Average Volume of Previous 20 Completed Daily Candles`
- The comparison candle is **excluded** from its own 20-day average.
- Current incomplete intraday bars are **never** compared against full-day historical averages; if present, `provisional_volume_ratio` is stored separately and excluded by default.
- If fewer than 21 completed bars exist, `volume_ratio` is `None` with an explicit explanation in `indicator_unavailable_reasons`.

## Fundamental Validation
- Missing `pe_ratio` stays `None` (`pe_status="missing"`) — **never** treated as `0`.
- Non-positive `pe_ratio <= 0` gets `pe_status="non_positive"` and is excluded from conventional low-P/E screening by default.
- Currency mismatches (e.g., USD returned for an NSE `.NS` stock) clear currency-scaled fields (`market_cap`, `week52_high`, `week52_low`).

## UI Freshness Labels (`frontend/src/components/TopBar.jsx`)
- `DAILY DATA` — completed daily candles over WebSocket.
- `DELAYED DATA` — active session with incomplete bar excluded/separated.
- `SNAPSHOT` — GitHub Pages static JSON snapshot mode (auto-checks every 60s).
- `STALE` — latest data exceeds staleness threshold.
- `DATA DEGRADED` — fallback universe (50 stocks) active; never claims 500 stocks were scanned.
- Yahoo Finance data is **never** labeled real-time.

## Observability (`DataQualityReport`)
Tracked per scan by `ScanCoordinator` and persisted in SQLite (`scan_runs`): `total_requested`, `successfully_retrieved_count`, `validated_count`, `failed_count`, `missing_data_count`, `failed_symbols`, `missing_fundamentals`, `stale_symbols`, `rejected_symbols`, `provider_errors`, `last_completed_session`, `calendar_source`, `calendar_note`, and `coverage_summary`.
