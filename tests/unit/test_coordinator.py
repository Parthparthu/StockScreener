"""Unit tests verifying genuine single-flight shared scanning in ScanCoordinator."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import threading
import time

import numpy as np
import pandas as pd
import pytest

from app.api.schemas import FundamentalRecord
from app.config import Settings
from app.data.coordinator import ScanCoordinator
from app.data.provider import MarketDataProvider
from app.data.universe import UniverseManager, UniverseResult


class CountingSlowProvider(MarketDataProvider):
    provider_name = "counting_mock"
    is_exchange_authoritative = False
    limitations = "Test double"

    def __init__(self, *, fail_once: bool = False):
        self._lock = threading.Lock()
        self.ohlcv_calls = 0
        self.fail_once = fail_once
        self._failed_already = False

    def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
        with self._lock:
            self.ohlcv_calls += 1
            should_fail = self.fail_once and not self._failed_already
            if should_fail:
                self._failed_already = True
        time.sleep(0.08)  # allow concurrent subscriber to join mid-flight
        if should_fail:
            return {}, ["simulated provider outage"]

        dates = pd.bdate_range(end="2026-12-22", periods=60)
        out = {}
        for t in tickers:
            closes = np.linspace(100.0, 120.0, 60)
            out[t] = pd.DataFrame(
                {
                    "Open": closes - 0.5,
                    "High": closes + 1.0,
                    "Low": closes - 1.0,
                    "Close": closes,
                    "Volume": np.full(60, 10_000.0),
                },
                index=dates,
            )
        return out, []

    def fetch_batch_fundamentals(self, tickers, sector_map):
        now_dt = datetime.now(timezone.utc)
        return (
            {
                t: FundamentalRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=12.0,
                    pe_status="positive",
                    currency="INR",
                )
                for t in tickers
            },
            [],
        )


def _make_coordinator(tmp_path, provider, tickers):
    settings = Settings(
        cache_dir=tmp_path / "cache",
        db_path=tmp_path / "test.db",
        log_file=tmp_path / "test.log",
        batch_size=50,
    )
    um = UniverseManager(cache_dir=settings.cache_dir)
    um.load_universe = lambda market: UniverseResult(
        market=market,
        tickers=tickers,
        sector_map={t: "IT" for t in tickers},
        source="mock_fixture",
        degraded=False,
    )
    return ScanCoordinator(settings=settings, provider=provider, universe_manager=um, database=None)


@pytest.mark.asyncio
async def test_two_concurrent_subscribers_share_single_scan(tmp_path):
    provider = CountingSlowProvider()
    tickers = [f"S{i}.NS" for i in range(100)]  # 2 batches
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    async def consume():
        batches = []
        async for state, batch in coordinator.scan_market_stream("NSE"):
            batches.append((state.total_scanned, len(batch)))
        return batches

    res1, res2 = await asyncio.gather(consume(), consume())
    # Exactly 2 batch calls total (NOT 4) across 2 concurrent subscribers!
    assert provider.ohlcv_calls == 2
    assert res1 == [(50, 50), (100, 50)]
    assert res2 == [(50, 50), (100, 50)]


@pytest.mark.asyncio
async def test_disconnecting_one_subscriber_does_not_cancel_other(tmp_path):
    provider = CountingSlowProvider()
    tickers = [f"S{i}.NS" for i in range(100)]  # 2 batches
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    async def early_disconnect():
        async for _state, _batch in coordinator.scan_market_stream("NSE"):
            break  # disconnect after first batch

    async def stay_connected():
        count = 0
        async for _state, batch in coordinator.scan_market_stream("NSE"):
            count += len(batch)
        return count

    _, total_received = await asyncio.gather(early_disconnect(), stay_connected())
    assert total_received == 100
    assert provider.ohlcv_calls == 2
    assert coordinator.get_subscriber_count("NSE") == 0
    assert coordinator.is_scan_active("NSE") is False


@pytest.mark.asyncio
async def test_failed_scan_reports_error_and_recovers(tmp_path):
    provider = CountingSlowProvider(fail_once=True)
    tickers = [f"S{i}.NS" for i in range(10)]
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    first_report = coordinator.get_latest_quality_report("NSE")
    assert first_report is not None
    assert first_report.validated_count == 0
    assert first_report.failed_count == 10
    assert coordinator.get_state("NSE").status == "error"

    # Second scan recovers cleanly
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    second_report = coordinator.get_latest_quality_report("NSE")
    assert second_report is not None
    assert second_report.validated_count == 10
    assert coordinator.get_state("NSE").status == "done"


@pytest.mark.asyncio
async def test_missing_symbol_in_fundamentals_map_handled_safely_and_distinguished_from_zero(tmp_path):
    class PartialFundProvider(MarketDataProvider):
        provider_name = "partial_fund_mock"
        is_exchange_authoritative = False
        limitations = "Test double"

        def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
            dates = pd.bdate_range(end="2026-12-22", periods=30)
            closes = np.linspace(100.0, 120.0, 30)
            df = pd.DataFrame(
                {
                    "Open": closes - 0.5,
                    "High": closes + 1.0,
                    "Low": closes - 1.0,
                    "Close": closes,
                    "Volume": np.full(30, 10_000.0),
                },
                index=dates,
            )
            return {t: df for t in tickers}, []

        def fetch_batch_fundamentals(self, tickers, sector_map):
            now_dt = datetime.now(timezone.utc)
            # Intentionally omit "MISSING.NS" completely from the returned dict!
            return {
                "GOOD.NS": FundamentalRecord(
                    symbol="GOOD.NS",
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=12.0,
                    pe_status="positive",
                    currency="INR",
                ),
                "ZERO.NS": FundamentalRecord(
                    symbol="ZERO.NS",
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=0.0,
                    pe_status="non_positive",
                    currency="INR",
                ),
            }, []

    coordinator = _make_coordinator(
        tmp_path, PartialFundProvider(), ["GOOD.NS", "ZERO.NS", "MISSING.NS"]
    )
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    state = coordinator.get_state("NSE")
    report = coordinator.get_latest_quality_report("NSE")
    assert state.status == "done"
    assert state.records_by_ticker["GOOD.NS"].pe_status == "positive"
    assert state.records_by_ticker["ZERO.NS"].pe_ratio == 0.0
    assert state.records_by_ticker["ZERO.NS"].pe_status == "non_positive"
    assert state.records_by_ticker["MISSING.NS"].pe_ratio is None
    assert state.records_by_ticker["MISSING.NS"].pe_status == "missing"
    assert report is not None
    assert "MISSING.NS" in report.missing_fundamentals
    assert "ZERO.NS" not in report.missing_fundamentals


@pytest.mark.asyncio
async def test_failed_refresh_preserves_previous_valid_snapshot_and_marks_stale(tmp_path):
    class FlakyRefreshProvider(MarketDataProvider):
        provider_name = "flaky_mock"
        is_exchange_authoritative = False
        limitations = "Test double"

        def __init__(self):
            self.fail_now = False
            self.close_end = 120.0

        def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
            if self.fail_now:
                return {}, ["temporary outage"]
            dates = pd.bdate_range(end="2026-12-22", periods=30)
            closes = np.linspace(100.0, self.close_end, 30)
            df = pd.DataFrame(
                {
                    "Open": closes - 0.5,
                    "High": closes + 1.0,
                    "Low": closes - 1.0,
                    "Close": closes,
                    "Volume": np.full(30, 10_000.0),
                },
                index=dates,
            )
            return {t: df for t in tickers}, []

        def fetch_batch_fundamentals(self, tickers, sector_map):
            now_dt = datetime.now(timezone.utc)
            return {
                t: FundamentalRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=14.0,
                    pe_status="positive",
                    currency="INR",
                )
                for t in tickers
            }, []

    provider = FlakyRefreshProvider()
    coordinator = _make_coordinator(tmp_path, provider, ["A.NS", "B.NS"])

    # 1. Initial successful scan
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    first_state = coordinator.get_state("NSE")
    first_success_ts = first_state.quality_report.last_successful_scan
    assert first_state.status == "done"
    assert first_state.records_by_ticker["A.NS"].price == 120.0

    # 2. Failed refresh retains previous valid records and exposes stale/error state
    provider.fail_now = True
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    failed_state = coordinator.get_state("NSE")
    assert failed_state.status == "error"
    assert "retaining previous valid snapshot" in failed_state.last_error.lower()
    assert len(failed_state.records_by_ticker) == 2
    assert failed_state.records_by_ticker["A.NS"].price == 120.0
    assert failed_state.quality_report.freshness_status == "stale"
    assert failed_state.quality_report.last_successful_scan == first_success_ts
    assert "temporary outage" in failed_state.quality_report.provider_errors

    # 3. Subsequent successful refresh atomically replaces previous snapshot
    provider.fail_now = False
    provider.close_end = 150.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    recovered_state = coordinator.get_state("NSE")
    assert recovered_state.status == "done"
    assert recovered_state.records_by_ticker["A.NS"].price == 150.0
    assert recovered_state.quality_report.freshness_status == "historical"


def _make_df(end_price: float = 120.0) -> pd.DataFrame:
    dates = pd.bdate_range(end="2026-12-22", periods=30)
    closes = np.linspace(100.0, end_price, 30)
    return pd.DataFrame(
        {
            "Open": closes - 0.5,
            "High": closes + 1.0,
            "Low": closes - 1.0,
            "Close": closes,
            "Volume": np.full(30, 10_000.0),
        },
        index=dates,
    )


class PartialCoverageProvider(MarketDataProvider):
    provider_name = "partial_coverage_mock"
    is_exchange_authoritative = False
    limitations = "Test double"

    def __init__(self, valid_count: int, close_end: float = 120.0):
        self.valid_count = valid_count
        self.close_end = close_end

    def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
        # Deterministic: return data only for symbols whose index < self.valid_count
        df = _make_df(self.close_end)
        out = {}
        for t in tickers:
            idx = int(t.split(".")[0][1:])
            if idx < self.valid_count:
                out[t] = df
        return out, []

    def fetch_batch_fundamentals(self, tickers, sector_map):
        now_dt = datetime.now(timezone.utc)
        return {
            t: FundamentalRecord(
                symbol=t,
                provider=self.provider_name,
                retrieved_at=now_dt,
                pe_ratio=14.0,
                pe_status="positive",
                currency="INR",
            )
            for t in tickers
        }, []


@pytest.mark.asyncio
async def test_partial_collapse_5_of_500_does_not_replace_previous_snapshot(tmp_path):
    provider = PartialCoverageProvider(valid_count=500, close_end=120.0)
    tickers = [f"S{i}.NS" for i in range(500)]
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    # Initial complete 500/500 snapshot
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    first_state = coordinator.get_state("NSE")
    first_ts = first_state.quality_report.last_successful_scan
    assert first_state.quality_report.snapshot_accepted is True
    assert len(first_state.records_by_ticker) == 500

    # Collapse refresh: only 5 / 500 validate
    provider.valid_count = 5
    provider.close_end = 999.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    after = coordinator.get_state("NSE")
    assert after.status == "error"
    assert len(after.records_by_ticker) == 500
    assert after.records_by_ticker["S0.NS"].price == 120.0
    assert after.quality_report.snapshot_accepted is False
    assert after.quality_report.freshness_status == "stale"
    assert after.quality_report.last_successful_scan == first_ts
    assert after.quality_report.coverage_summary == "5 / 500 symbols successfully validated"
    assert after.quality_report.validated_count == 5
    assert after.quality_report.failed_count == 495
    assert "universe coverage" in after.quality_report.rejection_reason
    assert "retention" in after.quality_report.rejection_reason
    assert after.last_accepted_report is not None
    assert after.last_accepted_report.validated_count == 500


@pytest.mark.asyncio
async def test_refresh_below_and_above_threshold(tmp_path):
    provider = PartialCoverageProvider(valid_count=100, close_end=120.0)
    tickers = [f"S{i}.NS" for i in range(100)]
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    # Initial 100/100 snapshot
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    first_ts = coordinator.get_state("NSE").quality_report.last_successful_scan

    # 79 / 100 is below 80% default threshold -> rejected
    provider.valid_count = 79
    provider.close_end = 135.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    rejected = coordinator.get_state("NSE")
    assert rejected.quality_report.snapshot_accepted is False
    assert rejected.quality_report.last_successful_scan == first_ts
    assert rejected.quality_report.coverage_summary == "79 / 100 symbols successfully validated"
    assert len(rejected.records_by_ticker) == 100
    assert rejected.records_by_ticker["S0.NS"].price == 120.0

    # 85 / 100 meets both >= 80% thresholds -> accepted & swapped atomically
    provider.valid_count = 85
    provider.close_end = 150.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    accepted = coordinator.get_state("NSE")
    assert accepted.status == "done"
    assert accepted.quality_report.snapshot_accepted is True
    assert accepted.quality_report.rejection_reason is None
    assert accepted.quality_report.freshness_status == "partially_validated"
    assert len(accepted.records_by_ticker) == 85
    assert accepted.records_by_ticker["S0.NS"].price == 150.0
    assert accepted.last_accepted_report.validated_count == 85


@pytest.mark.asyncio
async def test_partial_initial_scan_accepted_and_labeled_partially_validated(tmp_path):
    provider = PartialCoverageProvider(valid_count=3, close_end=115.0)
    tickers = [f"S{i}.NS" for i in range(10)]
    coordinator = _make_coordinator(tmp_path, provider, tickers)

    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    state = coordinator.get_state("NSE")
    assert state.status == "done"
    assert state.quality_report.snapshot_accepted is True
    assert state.quality_report.freshness_status == "partially_validated"
    assert state.quality_report.coverage_summary == "3 / 10 symbols successfully validated"
    assert len(state.records_by_ticker) == 3


def test_snapshot_threshold_config_bounds():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(min_snapshot_universe_coverage_ratio=0.0)
    with pytest.raises(ValidationError):
        Settings(min_snapshot_universe_coverage_ratio=1.1)
    with pytest.raises(ValidationError):
        Settings(min_snapshot_retention_ratio=0.0)
    with pytest.raises(ValidationError):
        Settings(min_snapshot_retention_ratio=1.5)


@pytest.mark.asyncio
async def test_retention_uses_ticker_overlap_not_raw_count(tmp_path):
    """
    Previous snapshot: 100 tickers (OLD0..OLD99).
    New requested universe: 100 tickers (20 old + 80 new).
    85 tickers validate (20 old + 65 new):
      - coverage_ratio = 85 / 100 = 0.85 (passes 80%)
      - retention_ratio = 20 / 100 = 0.20 (fails 80% -> refresh rejected)
    """
    old_tickers = [f"OLD{i}.NS" for i in range(100)]
    new_universe = [f"OLD{i}.NS" for i in range(20)] + [f"NEW{i}.NS" for i in range(80)]
    valid_set_on_refresh = set(new_universe[:85])  # all 20 OLD + first 65 NEW

    class OverlapProvider(MarketDataProvider):
        provider_name = "overlap_mock"
        is_exchange_authoritative = False
        limitations = "Test double"

        def __init__(self):
            self.allowed = set(old_tickers)
            self.close_end = 120.0

        def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
            df = _make_df(self.close_end)
            return {t: df for t in tickers if t in self.allowed}, []

        def fetch_batch_fundamentals(self, tickers, sector_map):
            now_dt = datetime.now(timezone.utc)
            return {
                t: FundamentalRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=14.0,
                    pe_status="positive",
                    currency="INR",
                )
                for t in tickers
            }, []

    provider = OverlapProvider()
    current_tickers = list(old_tickers)
    settings = Settings(
        cache_dir=tmp_path / "cache",
        db_path=tmp_path / "test.db",
        log_file=tmp_path / "test.log",
        batch_size=50,
    )
    um = UniverseManager(cache_dir=settings.cache_dir)
    um.load_universe = lambda market: UniverseResult(
        market=market,
        tickers=list(current_tickers),
        sector_map={t: "IT" for t in current_tickers},
        source="mock_fixture",
        degraded=False,
    )
    coordinator = ScanCoordinator(
        settings=settings, provider=provider, universe_manager=um, database=None
    )

    # 1. Initial complete 100-ticker snapshot (OLD0..OLD99)
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    first = coordinator.get_state("NSE")
    first_ts = first.quality_report.last_successful_scan
    assert first.quality_report.snapshot_accepted is True
    assert first.quality_report.retention_ratio is None  # no prior snapshot
    assert first.quality_report.retained_overlap_count is None
    assert len(first.records_by_ticker) == 100

    # 2. Refresh with 20 old + 80 new tickers, 85 validated (20 old + 65 new)
    current_tickers = list(new_universe)
    provider.allowed = set(valid_set_on_refresh)
    provider.close_end = 999.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    after = coordinator.get_state("NSE")
    assert after.status == "error"
    assert after.quality_report.coverage_ratio == pytest.approx(0.85)
    assert after.quality_report.retention_ratio == pytest.approx(0.20)
    assert after.quality_report.retained_overlap_count == 20
    assert after.quality_report.snapshot_accepted is False
    assert after.quality_report.freshness_status == "stale"
    assert "retention 20.0% (20/100) < 80% minimum" in after.quality_report.rejection_reason
    assert after.quality_report.last_successful_scan == first_ts
    assert after.quality_report.coverage_summary == "85 / 100 symbols successfully validated"

    # Previous snapshot and previous accepted report remain completely unchanged
    assert set(after.records_by_ticker.keys()) == set(old_tickers)
    assert after.records_by_ticker["OLD0.NS"].price == 120.0
    assert after.last_accepted_report is not None
    assert after.last_accepted_report.validated_count == 100
    assert after.last_accepted_report.last_successful_scan == first_ts


@pytest.mark.asyncio
async def test_degraded_fallback_50_of_500_does_not_replace_accepted_snapshot(tmp_path):
    """
    Expected universe: 500 tickers.
    Degraded fallback: 50 tickers, all 50 validate.
    Existing accepted snapshot: 500 tickers.
    Expected result:
      - coverage denominator stays 500 (not fallback length 50) -> coverage_ratio = 0.10
      - refresh rejected explicitly due to degraded fallback, coverage, and retention
      - previous 500 records, last_successful_scan, and last_accepted_report preserved
      - attempt marked universe_degraded=True and freshness_status="stale"
    """
    full_tickers = [f"S{i}.NS" for i in range(500)]
    fallback_50 = full_tickers[:50]
    provider = PartialCoverageProvider(valid_count=500, close_end=120.0)

    settings = Settings(
        cache_dir=tmp_path / "cache",
        db_path=tmp_path / "test.db",
        log_file=tmp_path / "test.log",
        batch_size=100,
    )
    um = UniverseManager(cache_dir=settings.cache_dir)
    current_universe = UniverseResult(
        market="NSE",
        tickers=full_tickers,
        sector_map={t: "IT" for t in full_tickers},
        source="nse_india_csv",
        degraded=False,
        expected_count=500,
    )
    um.load_universe = lambda market: current_universe

    coordinator = ScanCoordinator(
        settings=settings, provider=provider, universe_manager=um, database=None
    )

    # 1. Initial complete 500/500 non-degraded snapshot
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass
    first = coordinator.get_state("NSE")
    first_ts = first.quality_report.last_successful_scan
    assert first.quality_report.snapshot_accepted is True
    assert first.quality_report.universe_degraded is False
    assert first.quality_report.total_requested == 500
    assert len(first.records_by_ticker) == 500

    # 2. Refresh hits degraded 50-ticker fallback where ALL 50 fallback tickers validate
    current_universe = UniverseResult(
        market="NSE",
        tickers=fallback_50,
        sector_map={t: "IT" for t in fallback_50},
        source="bundled_fallback_nifty50",
        degraded=True,
        expected_count=500,
    )
    provider.valid_count = 50
    provider.close_end = 999.0
    async for _s, _b in coordinator.scan_market_stream("NSE"):
        pass

    after = coordinator.get_state("NSE")
    assert after.status == "error"
    assert after.total_universe == 500
    assert after.quality_report.snapshot_accepted is False
    assert after.quality_report.universe_degraded is True
    assert after.quality_report.freshness_status == "stale"
    assert after.quality_report.total_requested == 500
    assert after.quality_report.validated_count == 50
    assert after.quality_report.coverage_ratio == pytest.approx(0.10)
    assert after.quality_report.retention_ratio == pytest.approx(0.10)
    assert after.quality_report.retained_overlap_count == 50
    assert after.quality_report.coverage_summary == "50 / 500 symbols successfully validated"
    assert "degraded fallback universe" in after.quality_report.rejection_reason
    assert "universe coverage 10.0% (50/500) < 80% minimum" in after.quality_report.rejection_reason
    assert "retention 10.0% (50/500) < 80% minimum" in after.quality_report.rejection_reason
    assert after.quality_report.last_successful_scan == first_ts

    # Previous 500-ticker snapshot and last accepted report remain completely preserved
    assert len(after.records_by_ticker) == 500
    assert after.records_by_ticker["S0.NS"].price == 120.0
    assert after.last_accepted_report is not None
    assert after.last_accepted_report.validated_count == 500
    assert after.last_accepted_report.universe_degraded is False
    assert after.last_accepted_report.last_successful_scan == first_ts
