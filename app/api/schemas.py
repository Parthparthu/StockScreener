"""
app/api/schemas.py
------------------
Typed Pydantic v2 schemas for market data, validation, screening, and API I/O.
Rejects NaN/Infinite floats explicitly across all boundaries.
"""

from __future__ import annotations

from datetime import datetime
import math
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _require_finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Numeric value must be finite (cannot be NaN or Infinity)")
    return value


FiniteFloat = Annotated[float, AfterValidator(_require_finite)]

MarketCode = Literal["NSE", "NYSE"]
SortField = Literal[
    "volume_ratio",
    "rsi",
    "pe_ratio",
    "day_change_pct",
    "market_cap",
    "price",
]
SortOrder = Literal["asc", "desc"]
FreshnessStatus = Literal[
    "current",
    "delayed",
    "historical",
    "stale",
    "unavailable",
    "partially_validated",
]
ValidationStatus = Literal["valid", "warning", "rejected"]
PEStatus = Literal["positive", "non_positive", "missing"]
MissingDataPolicy = Literal["exclude", "include_flagged"]


class ScreenerFilterConfig(BaseModel):
    """Validated screener filter and sort configuration."""

    model_config = ConfigDict(extra="ignore")

    market: MarketCode = "NSE"
    pe_max: FiniteFloat = Field(default=20.0, ge=1.0, le=200.0)
    volume_min: FiniteFloat = Field(default=2.0, ge=0.5, le=20.0)
    rsi_min: FiniteFloat = Field(default=50.0, ge=1.0, le=99.0)
    sort_by: SortField = "volume_ratio"
    sort_order: SortOrder = "desc"
    exclude_non_positive_pe: bool = True
    missing_data_policy: MissingDataPolicy = "exclude"
    include_provisional_volume: bool = False


class FundamentalRecord(BaseModel):
    """Validated fundamental snapshot for a single equity."""

    symbol: str
    provider: str
    retrieved_at: datetime
    pe_ratio: FiniteFloat | None = None
    pe_status: PEStatus = "missing"
    market_cap: int | None = None
    week52_high: FiniteFloat | None = None
    week52_low: FiniteFloat | None = None
    sector: str = "N/A"
    currency: str | None = None
    exchange: str | None = None
    fetch_failed: bool = False
    error_reason: str | None = None


class StockRecord(BaseModel):
    """Validated equity metrics record combining technicals, fundamentals, and metadata."""

    ticker: str
    exchange: str
    provider: str
    timeframe: str = "1d"
    timestamp: str | None = None
    last_candle_at: str | None = None
    retrieved_at: str
    freshness_status: FreshnessStatus
    is_delayed_or_historical: bool = True
    is_provisional_candle: bool = False
    validation_status: ValidationStatus
    validation_issues: list[str] = Field(default_factory=list)

    # Core price & technicals (computed on completed daily candles unless noted)
    price: FiniteFloat | None = None
    day_change_pct: FiniteFloat | None = None
    volume_ratio: FiniteFloat | None = None
    provisional_volume_ratio: FiniteFloat | None = None
    rsi: FiniteFloat | None = None
    sma_50: FiniteFloat | None = None
    sma_200: FiniteFloat | None = None
    ema_20: FiniteFloat | None = None
    atr_14: FiniteFloat | None = None
    avg_traded_value_20d: FiniteFloat | None = None
    distance_from_52w_high_pct: FiniteFloat | None = None

    # Fundamentals
    pe_ratio: FiniteFloat | None = None
    pe_status: PEStatus = "missing"
    market_cap: int | None = None
    week52_high: FiniteFloat | None = None
    week52_low: FiniteFloat | None = None
    sector: str = "N/A"
    currency: str | None = None

    # Optional rank when returned as a ranked candidate
    rank: int | None = None


class DataQualityReport(BaseModel):
    """Observability and coverage metrics for a universe scan."""

    market: MarketCode
    provider: str
    provider_limitations: str
    universe_source: str
    universe_degraded: bool = False
    survivorship_note: str
    total_requested: int = 0
    successfully_validated: int = 0
    failed_symbols: list[str] = Field(default_factory=list)
    missing_fundamentals: list[str] = Field(default_factory=list)
    stale_symbols: list[str] = Field(default_factory=list)
    rejected_symbols: list[str] = Field(default_factory=list)
    provider_errors: list[str] = Field(default_factory=list)
    duration_seconds: FiniteFloat = 0.0
    last_successful_scan: str | None = None
    freshness_status: FreshnessStatus = "unavailable"
    coverage_summary: str = "0 / 0 symbols successfully validated"


class HealthResponse(BaseModel):
    """API health and safety posture summary."""

    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    paper_only: Literal[True] = True
    live_trading_enabled: Literal[False] = False
    markets: dict[str, DataQualityReport] = Field(default_factory=dict)
