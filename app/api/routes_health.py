"""
app/api/routes_health.py
------------------------
System health, safety-posture, and market-data quality endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.schemas import DataQualityReport, HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse:
    """Return service health, PAPER_ONLY posture, and latest market coverage."""
    settings = request.app.state.settings
    coordinator = request.app.state.coordinator

    markets: dict[str, DataQualityReport] = {}
    overall_degraded = False
    for market in ("NSE", "NYSE"):
        report = coordinator.get_latest_quality_report(market)
        if report is not None:
            markets[market] = report
            if report.universe_degraded or report.freshness_status in ("stale", "unavailable"):
                overall_degraded = True

    return HealthResponse(
        status="degraded" if overall_degraded else "ok",
        app_name=settings.app_name,
        version=settings.app_version,
        paper_only=settings.paper_only,
        live_trading_enabled=settings.live_trading_enabled,
        markets=markets,
    )


@router.get("/data-quality")
async def get_data_quality(request: Request) -> dict:
    """Return latest data-quality and coverage metrics for all markets."""
    coordinator = request.app.state.coordinator
    db = request.app.state.database
    reports = {}
    for market in ("NSE", "NYSE"):
        rep = coordinator.get_latest_quality_report(market)
        reports[market] = rep.model_dump() if rep is not None else None

    recent_runs = db.get_recent_scan_runs(limit=10) if db is not None else []
    return {"markets": reports, "recent_runs": recent_runs}
