"""
scripts/export_snapshot.py
--------------------------
Generates static JSON market snapshots (nse.json, nyse.json) using the
screener universe and fetcher modules so the frontend can run serverless
on GitHub Pages without a live Python backend.

Usage:
    python scripts/export_snapshot.py --out frontend/dist/data
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys

import yfinance as yf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

tz_cache_dir = PROJECT_ROOT / "cache" / "yf_tz_cache"
tz_cache_dir.mkdir(parents=True, exist_ok=True)
if hasattr(yf, "set_tz_cache_location"):
    yf.set_tz_cache_location(str(tz_cache_dir))

from screener.fetcher import scan_universe
from screener.universe import get_nifty500_tickers, get_sp500_tickers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("export_snapshot")


async def export_market(market: str, out_dir: Path) -> dict:
    """Scan all tickers for a market and write <market>.json."""
    if market == "NSE":
        tickers = await asyncio.to_thread(get_nifty500_tickers)
        filename = "nse.json"
    elif market == "NYSE":
        tickers = await asyncio.to_thread(get_sp500_tickers)
        filename = "nyse.json"
    else:
        raise ValueError(f"Unsupported market: {market}")

    total_universe = len(tickers)
    stocks_by_ticker: dict[str, dict] = {}
    total_scanned = 0

    logger.info("Exporting %s snapshot (%d tickers)...", market, total_universe)
    async for batch, scanned in scan_universe(tickers, {}):
        for item in batch:
            stocks_by_ticker[item["ticker"]] = item
        total_scanned = scanned

    payload = {
        "market": market,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_universe": total_universe,
        "total_scanned": total_scanned,
        "stocks": list(stocks_by_ticker.values()),
    }

    out_file = out_dir / filename
    out_file.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    logger.info(
        "Wrote %s (%d usable stocks out of %d universe)",
        out_file,
        len(payload["stocks"]),
        total_universe,
    )
    return payload


async def main() -> int:
    parser = argparse.ArgumentParser(description="Export static StockScreener JSON snapshots.")
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "frontend" / "public" / "data",
        help="Output directory for nse.json and nyse.json",
    )
    parser.add_argument(
        "--markets",
        nargs="+",
        default=["NSE", "NYSE"],
        choices=["NSE", "NYSE"],
        help="Markets to export",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    summary = {}
    for market in args.markets:
        try:
            data = await export_market(market, args.out)
            summary[market] = {
                "stocks": len(data["stocks"]),
                "total_universe": data["total_universe"],
                "generated_at": data["generated_at"],
            }
        except Exception as exc:
            logger.error("Failed to export %s: %s", market, exc, exc_info=True)
            return 1

    meta_file = args.out / "meta.json"
    meta_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Export complete: %s", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
