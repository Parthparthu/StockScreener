"""Unit tests for config safety guardrails, Pydantic schemas, and screening filters."""

from __future__ import annotations

from datetime import datetime, timezone
import math

from pydantic import ValidationError
import pytest

from app.analytics.screener import apply_filters, rank_stocks
from app.api.schemas import ScreenerFilterConfig, StockRecord
from app.config import Settings


def _make_stock(
    ticker: str,
    *,
    pe_ratio: float | None = 15.0,
    volume_ratio: float | None = 2.5,
    rsi: float | None = 60.0,
    validation_status: str = "valid",
    market_cap: int | None = 1000,
) -> StockRecord:
    now_iso = datetime.now(timezone.utc).isoformat()
    pe_status = (
        "missing"
        if pe_ratio is None
        else ("non_positive" if pe_ratio <= 0 else "positive")
    )
    return StockRecord(
        ticker=ticker,
        exchange="NSE",
        provider="test",
        retrieved_at=now_iso,
        freshness_status="historical",
        validation_status=validation_status,
        price=100.0,
        volume_ratio=volume_ratio,
        rsi=rsi,
        pe_ratio=pe_ratio,
        pe_status=pe_status,
        market_cap=market_cap,
    )


def test_settings_enforces_paper_only():
    s = Settings()
    assert s.paper_only is True
    assert s.live_trading_enabled is False

    with pytest.raises(ValidationError):
        Settings(paper_only=False)
    with pytest.raises(ValidationError):
        Settings(live_trading_enabled=True)


def test_filter_config_rejects_nan_and_infinity():
    with pytest.raises(ValidationError):
        ScreenerFilterConfig(pe_max=math.nan)
    with pytest.raises(ValidationError):
        ScreenerFilterConfig(volume_min=math.inf)
    with pytest.raises(ValidationError):
        ScreenerFilterConfig(rsi_min=-5.0)


def test_apply_filters_excludes_non_positive_pe_and_rejected_and_missing():
    records = [
        _make_stock("GOOD.NS", pe_ratio=14.0, volume_ratio=3.0, rsi=65.0),
        _make_stock("NEGPE.NS", pe_ratio=-8.0, volume_ratio=4.0, rsi=70.0),
        _make_stock("ZEROPE.NS", pe_ratio=0.0, volume_ratio=4.0, rsi=70.0),
        _make_stock("MISSING.NS", pe_ratio=None, volume_ratio=4.0, rsi=70.0),
        _make_stock("REJECTED.NS", pe_ratio=10.0, volume_ratio=5.0, rsi=70.0, validation_status="rejected"),
    ]

    cfg_default = ScreenerFilterConfig()
    passed = apply_filters(records, cfg_default)
    assert [r.ticker for r in passed] == ["GOOD.NS"]

    cfg_include_missing = ScreenerFilterConfig(missing_data_policy="include_flagged")
    passed_with_missing = apply_filters(records, cfg_include_missing)
    assert [r.ticker for r in passed_with_missing] == ["GOOD.NS", "MISSING.NS"]


def test_rank_stocks_places_none_last_and_caps_top_n():
    records = [
        _make_stock("A.NS", volume_ratio=2.5, market_cap=None),
        _make_stock("B.NS", volume_ratio=3.5, market_cap=500),
        _make_stock("C.NS", volume_ratio=4.5, market_cap=200),
    ]
    cfg = ScreenerFilterConfig(sort_by="market_cap", sort_order="asc")
    ranked = rank_stocks(records, cfg, top_n=2)
    assert [r["ticker"] for r in ranked] == ["C.NS", "B.NS"]
    assert [r["rank"] for r in ranked] == [1, 2]
