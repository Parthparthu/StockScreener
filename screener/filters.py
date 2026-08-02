"""
screener/filters.py
-------------------
Applies P/E, Volume Ratio, and RSI filters to a list of stock data dicts,
and sorts the results by a chosen column.
"""

from __future__ import annotations
import logging

logger = logging.getLogger(__name__)


def apply_filters(
    stocks: list[dict],
    pe_max: float = 20.0,
    volume_min: float = 2.0,
    rsi_min: float = 50.0,
) -> list[dict]:
    """
    Filter stocks by the three core criteria.

    A stock passes if:
      - P/E ratio is available AND pe_ratio <= pe_max
      - volume_ratio is available AND volume_ratio >= volume_min
      - RSI is available AND rsi >= rsi_min

    Returns the list of passing stock dicts.
    """
    passed = []
    for stock in stocks:
        pe = stock.get("pe_ratio")
        vol_ratio = stock.get("volume_ratio")
        rsi = stock.get("rsi")

        if pe is None or vol_ratio is None or rsi is None:
            continue
        if pe > pe_max:
            continue
        if vol_ratio < volume_min:
            continue
        if rsi < rsi_min:
            continue

        passed.append(stock)

    return passed


def rank_stocks(
    stocks: list[dict],
    sort_by: str = "volume_ratio",
    sort_order: str = "desc",
    top_n: int = 20,
) -> list[dict]:
    """
    Sort filtered stocks by the chosen column and return the top N.

    Valid sort_by values:
      volume_ratio, rsi, pe_ratio, day_change_pct, market_cap, price
    """
    valid_keys = {
        "volume_ratio", "rsi", "pe_ratio",
        "day_change_pct", "market_cap", "price",
    }
    if sort_by not in valid_keys:
        logger.warning("Unknown sort key '%s'; defaulting to volume_ratio", sort_by)
        sort_by = "volume_ratio"

    reverse = sort_order.lower() != "asc"

    def sort_key(s: dict):
        val = s.get(sort_by)
        # Put None values at the end regardless of sort direction
        if val is None:
            return float("-inf") if reverse else float("inf")
        return val

    sorted_stocks = sorted(stocks, key=sort_key, reverse=reverse)
    # Add rank field
    ranked = []
    for i, stock in enumerate(sorted_stocks[:top_n], start=1):
        ranked.append({**stock, "rank": i})
    return ranked
