"""
scripts/export_snapshot.py
--------------------------
Generates static JSON market snapshots (nse.json, nyse.json, meta.json) using
the validated app.data pipeline so the frontend can run serverless on GitHub
Pages without a live Python backend.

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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings
from app.data.coordinator import ScanCoordinator
from app.data.universe import UniverseManager
from app.data.yahoo_provider import YahooFinanceProvider

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("export_snapshot")


async def export_market(
    coordinator: ScanCoordinator,
    market: str,
    out_dir: Path,
) -> dict:
    """Scan all tickers for a market using the validated pipeline and write <market>.json."""
    async for _state, _batch in coordinator.scan_market_stream(market):
        pass

    state = coordinator.get_state(market)
    report = state.quality_report
    stocks = [rec.model_dump() for rec in state.records_by_ticker.values()]
    generated_at = datetime.now(timezone.utc).isoformat()

    payload = {
        "market": market,
        "generated_at": generated_at,
        "total_universe": state.total_universe,
        "total_scanned": state.total_scanned,
        "successfully_validated": len(stocks),
        "coverage_summary": (
            report.coverage_summary if report else f"{len(stocks)} / {state.total_universe}"
        ),
        "freshness_status": report.freshness_status if report else "historical",
        "universe_degraded": report.universe_degraded if report else False,
        "provider": report.provider if report else "yahoo_finance_unofficial",
        "last_completed_session": report.last_completed_session if report else None,
        "calendar_source": report.calendar_source if report else "fallback_fixed_holidays",
        "calendar_note": report.calendar_note if report else "",
        "quality_report": report.model_dump() if report else None,
        "stocks": stocks,
    }

    filename = "nse.json" if market == "NSE" else "nyse.json"
    out_file = out_dir / filename
    out_file.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    logger.info("Wrote %s (%s)", out_file, payload["coverage_summary"])
    return payload


async def main() -> int:
    parser = argparse.ArgumentParser(description="Export static StockScreener JSON snapshots.")
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "frontend" / "dist" / "data",
        help="Output directory for nse.json, nyse.json, and meta.json",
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

    settings = get_settings()
    universe_manager = UniverseManager(
        cache_dir=settings.cache_dir,
        ttl_seconds=settings.universe_cache_ttl_s,
    )
    provider = YahooFinanceProvider(
        cache_dir=settings.cache_dir,
        request_timeout_s=settings.request_timeout_s,
        max_retries=settings.max_retries,
        retry_backoff_s=settings.retry_backoff_s,
        max_retry_delay_s=settings.max_retry_delay_s,
        info_cache_ttl_s=settings.info_cache_ttl_s,
    )
    coordinator = ScanCoordinator(
        settings=settings,
        provider=provider,
        universe_manager=universe_manager,
        database=None,
    )

    summary = {}
    for market in args.markets:
        try:
            data = await export_market(coordinator, market, args.out)
            summary[market] = {
                "stocks": data["successfully_validated"],
                "total_universe": data["total_universe"],
                "coverage_summary": data["coverage_summary"],
                "freshness_status": data["freshness_status"],
                "universe_degraded": data["universe_degraded"],
                "last_completed_session": data["last_completed_session"],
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
