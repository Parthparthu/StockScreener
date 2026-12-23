"""
app/data/coordinator.py
-----------------------
Genuine single-flight per-market scan coordinator with subscriber fan-out.

When multiple WebSocket clients subscribe to the same market concurrently:
  - Only ONE active provider scan runs per market.
  - All subscribers receive the same live progress batches and final report.
  - Disconnecting one subscriber NEVER cancels the scan for remaining subscribers.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import time
from typing import AsyncGenerator

from app.analytics.indicators import compute_stock_indicators
from app.api.schemas import (
    DataQualityReport,
    FreshnessStatus,
    FundamentalRecord,
    MarketCode,
    StockRecord,
)
from app.config import Settings
from app.data.provider import (
    MarketDataProvider,
    last_completed_trading_session,
)
from app.data.universe import UniverseManager
from app.data.validator import validate_fundamentals, validate_ohlcv
from app.storage.db import Database

logger = logging.getLogger(__name__)

_END_SENTINEL = object()


@dataclass
class MarketScanState:
    """In-memory snapshot and observability state for one market."""

    market: MarketCode
    status: str = "idle"
    progress: float = 0.0
    total_universe: int = 0
    total_scanned: int = 0
    records_by_ticker: dict[str, StockRecord] = field(default_factory=dict)
    quality_report: DataQualityReport | None = None
    last_accepted_report: DataQualityReport | None = None
    last_error: str | None = None


class ScanCoordinator:
    """Orchestrates single-flight validated market scans with fan-out subscribers."""

    def __init__(
        self,
        *,
        settings: Settings,
        provider: MarketDataProvider,
        universe_manager: UniverseManager,
        database: Database | None = None,
    ):
        self.settings = settings
        self.provider = provider
        self.universe_manager = universe_manager
        self.database = database

        self._locks: dict[MarketCode, asyncio.Lock] = {
            "NSE": asyncio.Lock(),
            "NYSE": asyncio.Lock(),
        }
        self._active_tasks: dict[MarketCode, asyncio.Task | None] = {
            "NSE": None,
            "NYSE": None,
        }
        self._subscribers: dict[MarketCode, set[asyncio.Queue]] = {
            "NSE": set(),
            "NYSE": set(),
        }
        self._states: dict[MarketCode, MarketScanState] = {
            "NSE": MarketScanState(market="NSE"),
            "NYSE": MarketScanState(market="NYSE"),
        }

    def get_state(self, market: MarketCode) -> MarketScanState:
        return self._states[market]

    def get_subscriber_count(self, market: MarketCode) -> int:
        return len(self._subscribers[market])

    def is_scan_active(self, market: MarketCode) -> bool:
        task = self._active_tasks[market]
        return task is not None and not task.done()

    def get_latest_quality_report(self, market: MarketCode) -> DataQualityReport | None:
        in_mem = self._states[market].quality_report
        if in_mem is not None:
            return in_mem
        if self.database is not None:
            return self.database.get_latest_scan_run(market)
        return None

    def _broadcast(self, market: MarketCode, event: object) -> None:
        for q in list(self._subscribers[market]):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def _run_shared_scan(self, market: MarketCode) -> None:
        """Single background scan task shared by all active subscribers for `market`."""
        state = self._states[market]
        started_dt = datetime.now(timezone.utc)
        t0 = time.monotonic()
        exchange_info = self.provider.get_exchange_info(market)
        last_session_date, calendar_note = last_completed_trading_session(market, started_dt)

        had_previous_valid = bool(state.records_by_ticker)
        new_records_by_ticker: dict[str, StockRecord] = {}

        try:
            universe = await asyncio.to_thread(self.universe_manager.load_universe, market)
        except Exception as exc:
            logger.error("Universe load failed for %s: %s", market, exc)
            state.status = "error"
            state.last_error = (
                "Universe refresh failed; retaining previous valid snapshot."
                if had_previous_valid
                else "Failed to load ticker universe."
            )
            if state.quality_report is not None and had_previous_valid:
                state.quality_report = state.quality_report.model_copy(
                    update={
                        "freshness_status": "stale",
                        "snapshot_accepted": False,
                        "rejection_reason": "universe_load_failed",
                        "provider_errors": list(
                            dict.fromkeys([*state.quality_report.provider_errors, "universe_load_failed"])
                        ),
                    }
                )
            async with self._locks[market]:
                self._broadcast(market, _END_SENTINEL)
                self._active_tasks[market] = None
            return

        tickers = universe.tickers
        scan_total = len(tickers)
        prior_report = state.last_accepted_report or state.quality_report
        if universe.degraded:
            prior_expected = (
                prior_report.total_requested
                if (prior_report is not None and not prior_report.universe_degraded)
                else 0
            )
            total_expected = max(scan_total, universe.expected_count or 0, prior_expected)
        else:
            total_expected = scan_total

        state.status = "scanning"
        state.progress = 0.0
        state.total_universe = total_expected
        state.total_scanned = 0
        state.last_error = None
        # Do NOT clear state.records_by_ticker here — preserve the last valid snapshot
        # until the new scan completes with validated records.

        retrieved_symbols: set[str] = set()
        failed_symbols: list[str] = []
        missing_fundamentals: list[str] = []
        stale_symbols: list[str] = []
        rejected_symbols: list[str] = []
        provider_errors: list[str] = []

        try:
            batch_size = self.settings.batch_size
            batches = [tickers[i : i + batch_size] for i in range(0, scan_total, batch_size)]

            for batch in batches:
                ohlcv_map, ohlcv_errs = await asyncio.to_thread(
                    self.provider.fetch_batch_ohlcv,
                    batch,
                    self.settings.history_period,
                    "1d",
                )
                provider_errors.extend(ohlcv_errs)

                validated_candles = {}
                valid_symbols: list[str] = []
                now_utc = datetime.now(timezone.utc)

                for sym in batch:
                    raw_df = ohlcv_map.get(sym)
                    if raw_df is not None and not raw_df.empty:
                        retrieved_symbols.add(sym)

                    vres = validate_ohlcv(
                        sym,
                        market,
                        raw_df,
                        now_utc=now_utc,
                        stale_after_days=self.settings.stale_after_days,
                        price_jump_warn_pct=self.settings.price_jump_warn_pct,
                        min_completed_bars=16,
                    )
                    if vres.validation_status == "rejected":
                        rejected_symbols.append(sym)
                        if vres.freshness_status == "unavailable":
                            failed_symbols.append(sym)
                        continue
                    if vres.validation_state == "STALE":
                        stale_symbols.append(sym)

                    validated_candles[sym] = vres
                    valid_symbols.append(sym)

                fund_map, fund_errs = await asyncio.to_thread(
                    self.provider.fetch_batch_fundamentals,
                    valid_symbols,
                    universe.sector_map,
                )
                provider_errors.extend(fund_errs)

                batch_records: list[StockRecord] = []
                for sym in valid_symbols:
                    vres = validated_candles[sym]
                    raw_fund = fund_map.get(sym)
                    if raw_fund is None:
                        raw_fund = FundamentalRecord(
                            symbol=sym,
                            provider=self.provider.provider_name,
                            retrieved_at=now_utc,
                            pe_ratio=None,
                            pe_status="missing",
                            sector=universe.sector_map.get(sym, "N/A"),
                            fetch_failed=False,
                            error_reason="symbol_missing_from_fundamentals_map",
                        )
                    clean_fund, fund_issues, fund_details = validate_fundamentals(market, raw_fund)

                    if clean_fund.pe_status == "missing":
                        missing_fundamentals.append(sym)

                    ind = compute_stock_indicators(
                        completed_df=vres.completed_df,
                        provisional_df=vres.provisional_df,
                        week52_high_quote=clean_fund.week52_high,
                        volume_avg_days=self.settings.volume_avg_days,
                        rsi_period=self.settings.rsi_period,
                        atr_period=self.settings.atr_period,
                    )

                    all_issues = list(dict.fromkeys([*vres.issues, *fund_issues]))
                    all_details = [*vres.details, *fund_details]
                    if vres.validation_state == "STALE":
                        val_state = "STALE"
                        val_status = "warning"
                    elif all_issues:
                        val_state = "WARNING"
                        val_status = "warning"
                    else:
                        val_state = "VALID"
                        val_status = "valid"

                    record = StockRecord(
                        ticker=sym,
                        exchange=exchange_info.exchange_name,
                        provider=self.provider.provider_name,
                        timeframe="1d",
                        timestamp=now_utc.isoformat(),
                        last_candle_at=vres.last_candle_at,
                        retrieved_at=clean_fund.retrieved_at.isoformat(),
                        freshness_status=vres.freshness_status,
                        is_delayed_or_historical=True,
                        is_provisional_candle=vres.is_provisional_candle,
                        validation_status=val_status,
                        validation_issues=all_issues,
                        validation_state=val_state,
                        validation_details=all_details,
                        price=ind["price"],
                        day_change_pct=ind["day_change_pct"],
                        volume_ratio=ind["volume_ratio"],
                        provisional_volume_ratio=ind["provisional_volume_ratio"],
                        avg_volume_20d=ind["avg_volume_20d"],
                        rsi=ind["rsi"],
                        sma_20=ind["sma_20"],
                        sma_50=ind["sma_50"],
                        sma_200=ind["sma_200"],
                        ema_20=ind["ema_20"],
                        atr_14=ind["atr_14"],
                        avg_traded_value_20d=ind["avg_traded_value_20d"],
                        week52_high_computed=ind["week52_high_computed"],
                        week52_low_computed=ind["week52_low_computed"],
                        distance_from_52w_high_pct=ind["distance_from_52w_high_pct"],
                        indicator_unavailable_reasons=ind["unavailable_reasons"],
                        pe_ratio=clean_fund.pe_ratio,
                        pe_status=clean_fund.pe_status,
                        market_cap=clean_fund.market_cap,
                        week52_high=clean_fund.week52_high,
                        week52_low=clean_fund.week52_low,
                        sector=clean_fund.sector,
                        currency=clean_fund.currency or exchange_info.currency,
                    )
                    new_records_by_ticker[sym] = record
                    batch_records.append(record)

                state.total_scanned += len(batch)
                state.progress = (
                    round(min(state.total_scanned / scan_total, 1.0), 3) if scan_total else 1.0
                )
                self._broadcast(market, (state, batch_records))

            duration_s = round(time.monotonic() - t0, 2)
            completed_dt = datetime.now(timezone.utc)
            validated_count = len(new_records_by_ticker)
            previous_tickers = set(state.records_by_ticker.keys())
            new_validated_tickers = set(new_records_by_ticker.keys())
            previous_count = len(previous_tickers)
            failed_unique = sorted(set(failed_symbols))
            missing_unique = sorted(set(missing_fundamentals))
            stale_unique = sorted(set(stale_symbols))
            rejected_unique = sorted(set(rejected_symbols))

            # Explicit snapshot-acceptance policy:
            # - Initial scan (no prior snapshot): accept if at least 1 valid record exists;
            #   label clearly as "partially_validated" if below coverage threshold or degraded.
            # - Refresh (prior snapshot exists): never let a degraded fallback overwrite a
            #   non-degraded accepted snapshot, and require BOTH minimum intended-universe
            #   coverage ratio AND minimum ticker-overlap retention ratio vs the previous
            #   accepted snapshot.
            universe_coverage_ratio = (
                (validated_count / total_expected) if total_expected > 0 else 0.0
            )
            if previous_tickers:
                overlap_count: int | None = len(new_validated_tickers & previous_tickers)
                retention_ratio: float | None = overlap_count / previous_count
            else:
                overlap_count = None
                retention_ratio = None
            min_cov = self.settings.min_snapshot_universe_coverage_ratio
            min_ret = self.settings.min_snapshot_retention_ratio

            rejection_reasons: list[str] = []
            if validated_count == 0:
                rejection_reasons.append("No symbols passed market-data validation.")
            elif had_previous_valid:
                if universe.degraded and (prior_report is None or not prior_report.universe_degraded):
                    rejection_reasons.append(
                        f"degraded fallback universe ({universe.source}, {scan_total} of "
                        f"{total_expected} expected) cannot replace accepted snapshot "
                        f"({previous_count} symbols)"
                    )
                if universe_coverage_ratio < min_cov:
                    rejection_reasons.append(
                        f"universe coverage {universe_coverage_ratio * 100:.1f}% "
                        f"({validated_count}/{total_expected}) < {min_cov * 100:.0f}% minimum"
                    )
                if retention_ratio is not None and retention_ratio < min_ret:
                    rejection_reasons.append(
                        f"retention {retention_ratio * 100:.1f}% "
                        f"({overlap_count}/{previous_count}) < {min_ret * 100:.0f}% minimum"
                    )

            snapshot_accepted = len(rejection_reasons) == 0
            rejection_reason_text = "; ".join(rejection_reasons) if rejection_reasons else None

            if snapshot_accepted:
                # Atomically swap in the newly validated snapshot
                state.records_by_ticker = new_records_by_ticker
                below_cov_initial = universe_coverage_ratio < min_cov
                if (
                    universe.degraded
                    or below_cov_initial
                    or rejected_unique
                    or failed_unique
                    or stale_unique
                    or provider_errors
                ):
                    overall_freshness: FreshnessStatus = "partially_validated"
                elif any(r.is_provisional_candle for r in new_records_by_ticker.values()):
                    overall_freshness = "delayed"
                else:
                    overall_freshness = "historical"
                last_success_iso = completed_dt.isoformat()
                state.status = "done"
                state.last_error = None
            else:
                # Preserve previous valid snapshot and its last_successful_scan timestamp
                overall_freshness = "stale" if had_previous_valid else "unavailable"
                last_success_iso = (
                    prior_report.last_successful_scan
                    if (had_previous_valid and prior_report is not None)
                    else None
                )
                state.status = "error"
                state.last_error = (
                    f"Refresh rejected ({rejection_reason_text}); retaining previous valid snapshot "
                    f"({previous_count} symbols)."
                    if had_previous_valid
                    else rejection_reason_text
                )

            report = DataQualityReport(
                market=market,
                provider=self.provider.provider_name,
                provider_limitations=self.provider.limitations,
                universe_source=universe.source,
                universe_degraded=universe.degraded,
                survivorship_note=universe.survivorship_note,
                total_requested=total_expected,
                successfully_retrieved_count=len(retrieved_symbols),
                successfully_validated=validated_count,
                validated_count=validated_count,
                failed_count=len(failed_unique),
                missing_data_count=len(missing_unique),
                failed_symbols=failed_unique,
                missing_fundamentals=missing_unique,
                stale_symbols=stale_unique,
                rejected_symbols=rejected_unique,
                provider_errors=list(dict.fromkeys(provider_errors)),
                duration_seconds=duration_s,
                coverage_ratio=round(universe_coverage_ratio, 4),
                retention_ratio=(round(retention_ratio, 4) if retention_ratio is not None else None),
                retained_overlap_count=overlap_count,
                last_completed_session=last_session_date.isoformat(),
                last_successful_scan=last_success_iso,
                snapshot_accepted=snapshot_accepted,
                rejection_reason=rejection_reason_text,
                calendar_source=exchange_info.calendar_source,
                calendar_note=calendar_note,
                freshness_status=overall_freshness,
                coverage_summary=f"{validated_count} / {total_expected} symbols successfully validated",
            )

            state.quality_report = report
            if snapshot_accepted:
                state.last_accepted_report = report

            if self.database is not None:
                await asyncio.to_thread(
                    self.database.record_scan_run,
                    started_at=started_dt.isoformat(),
                    completed_at=completed_dt.isoformat(),
                    status=state.status,
                    report=report,
                )

            logger.info(
                "Shared scan %s complete in %.2fs: %s (retrieved=%d, missing_fund=%d, stale=%d, rejected=%d)",
                market,
                duration_s,
                report.coverage_summary,
                len(retrieved_symbols),
                len(missing_unique),
                len(stale_unique),
                len(rejected_unique),
            )
        except Exception as exc:
            logger.error("Shared scan %s crashed: %s", market, exc)
            state.status = "error"
            state.last_error = (
                "Refresh failed; retaining previous valid snapshot."
                if had_previous_valid
                else "Market data scan failed unexpectedly."
            )
            if state.quality_report is not None and had_previous_valid:
                state.quality_report = state.quality_report.model_copy(
                    update={
                        "freshness_status": "stale",
                        "snapshot_accepted": False,
                        "rejection_reason": "unexpected_scan_crash",
                    }
                )
        finally:
            async with self._locks[market]:
                self._broadcast(market, _END_SENTINEL)
                self._active_tasks[market] = None

    async def scan_market_stream(
        self,
        market: MarketCode,
    ) -> AsyncGenerator[tuple[MarketScanState, list[StockRecord]], None]:
        """
        Subscribe to the single active scan for `market` (starting one if none is
        running). Disconnecting this generator unsubscribes cleanly without
        cancelling the shared scan for other subscribers.
        """
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        async with self._locks[market]:
            self._subscribers[market].add(queue)
            task = self._active_tasks[market]
            if task is None or task.done():
                self._active_tasks[market] = asyncio.create_task(self._run_shared_scan(market))

        try:
            while True:
                item = await queue.get()
                if item is _END_SENTINEL:
                    break
                yield item
        finally:
            async with self._locks[market]:
                self._subscribers[market].discard(queue)
