"""
app/analytics/screener.py
-------------------------
Deterministic screening and ranking over validated StockRecord entries.
"""

from __future__ import annotations

import logging

from app.api.schemas import ScreenerFilterConfig, StockRecord

logger = logging.getLogger(__name__)

VALID_SORT_KEYS = {
    "volume_ratio",
    "rsi",
    "pe_ratio",
    "day_change_pct",
    "market_cap",
    "price",
}


def apply_filters(
    records: list[StockRecord],
    config: ScreenerFilterConfig,
) -> list[StockRecord]:
    """
    Filter validated StockRecord objects according to ScreenerFilterConfig.

    Key safety rules:
      - Rejected records never pass screening.
      - Missing P/E, volume_ratio, or RSI are never silently treated as 0.
      - Non-positive P/E (<= 0) is excluded by default when `exclude_non_positive_pe=True`.
    """
    passed: list[StockRecord] = []

    for rec in records:
        if rec.validation_status == "rejected":
            continue

        pe = rec.pe_ratio
        vol_ratio = (
            rec.provisional_volume_ratio
            if config.include_provisional_volume and rec.provisional_volume_ratio is not None
            else rec.volume_ratio
        )
        rsi = rec.rsi

        if vol_ratio is None or rsi is None:
            continue

        if pe is None:
            if config.missing_data_policy != "include_flagged":
                continue
        else:
            if config.exclude_non_positive_pe and pe <= 0:
                continue
            if pe > config.pe_max:
                continue

        if vol_ratio < config.volume_min:
            continue
        if rsi < config.rsi_min:
            continue

        passed.append(rec)

    return passed


def rank_stocks(
    records: list[StockRecord],
    config: ScreenerFilterConfig,
    top_n: int = 20,
) -> list[dict]:
    """Sort passing StockRecord items and serialize top N with 1-based rank."""
    sort_by = config.sort_by if config.sort_by in VALID_SORT_KEYS else "volume_ratio"
    reverse = config.sort_order.lower() != "asc"

    def sort_key(rec: StockRecord):
        val = getattr(rec, sort_by, None)
        if val is None:
            return float("-inf") if reverse else float("inf")
        return val

    sorted_records = sorted(records, key=sort_key, reverse=reverse)
    out: list[dict] = []
    for idx, rec in enumerate(sorted_records[:top_n], start=1):
        dumped = rec.model_dump()
        dumped["rank"] = idx
        out.append(dumped)
    return out
