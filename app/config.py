"""
app/config.py
-------------
Centralized, typed application configuration with explicit PAPER_ONLY guardrails.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and defaults."""

    model_config = SettingsConfigDict(
        env_prefix="STOCKSCREENER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Non-negotiable paper-only safety flags
    paper_only: Literal[True] = True
    live_trading_enabled: Literal[False] = False

    # Server & CORS
    app_name: str = "StockScreener"
    app_version: str = "1.1.0"
    host: str = "0.0.0.0"
    port: int = Field(default=8080, ge=1, le=65535)
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "https://parthparthu.github.io",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ]
    )

    # Paths
    cache_dir: Path = BASE_DIR / "cache"
    dist_dir: Path = BASE_DIR / "frontend" / "dist"
    db_path: Path = BASE_DIR / "data" / "stockscreener.db"
    log_file: Path = BASE_DIR / "screener.log"

    # Market data & resilience
    batch_size: int = Field(default=50, ge=1, le=100)
    history_period: str = "1y"
    volume_avg_days: int = Field(default=20, ge=5, le=60)
    rsi_period: int = Field(default=14, ge=5, le=50)
    atr_period: int = Field(default=14, ge=5, le=50)
    request_timeout_s: float = Field(default=20.0, ge=2.0, le=120.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_backoff_s: float = Field(default=1.0, ge=0.1, le=10.0)
    max_retry_delay_s: float = Field(default=10.0, ge=0.1, le=30.0)
    max_concurrent_batches: int = Field(default=1, ge=1, le=4)
    info_cache_ttl_s: int = Field(default=900, ge=60, le=86400)
    universe_cache_ttl_s: int = Field(default=86400, ge=300, le=604800)
    refresh_interval_s: int = Field(default=30, ge=10, le=3600)

    # Validation thresholds
    stale_after_days: int = Field(default=5, ge=1, le=30)
    price_jump_warn_pct: float = Field(default=50.0, ge=10.0, le=500.0)
    min_history_bars_rsi: int = Field(default=30, ge=15, le=200)

    # Snapshot acceptance policy (prevents severe partial failures from overwriting healthy snapshots)
    min_snapshot_universe_coverage_ratio: float = Field(default=0.80, gt=0.0, le=1.0)
    min_snapshot_retention_ratio: float = Field(default=0.80, gt=0.0, le=1.0)

    # Screening defaults
    default_market: Literal["NSE", "NYSE"] = "NSE"
    default_pe_max: float = Field(default=20.0, ge=1.0, le=200.0)
    default_volume_min: float = Field(default=2.0, ge=0.5, le=20.0)
    default_rsi_min: float = Field(default=50.0, ge=1.0, le=99.0)
    top_n_results: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def _enforce_paper_only_safety(self) -> "Settings":
        if not self.paper_only or self.live_trading_enabled:
            raise ValueError(
                "Real-money trading is permanently disabled. PAPER_ONLY must remain True."
            )
        return self


def get_settings() -> Settings:
    """Create a validated Settings instance."""
    return Settings()
