"""
app/api/routes_screener.py
--------------------------
Screener WebSocket endpoint and static/REST snapshot routes.
Preserves the existing WebSocket contract while adding data coverage, freshness,
Pydantic input validation, and shared per-market scan coordination.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.analytics.screener import apply_filters, rank_stocks
from app.api.schemas import ScreenerFilterConfig

logger = logging.getLogger(__name__)

router = APIRouter(tags=["screener"])


def _build_ws_snapshot(state, config: ScreenerFilterConfig, top_n: int) -> dict:
    records = list(state.records_by_ticker.values())
    filtered = apply_filters(records, config)
    ranked = rank_stocks(filtered, config, top_n=top_n)
    report = state.quality_report

    return {
        "status": state.status,
        "progress": state.progress,
        "total_scanned": state.total_scanned,
        "total_universe": state.total_universe,
        "market": config.market,
        "results": ranked,
        "coverage": (
            report.coverage_summary
            if report is not None
            else f"{len(records)} / {state.total_universe} symbols validated"
        ),
        "freshness": report.freshness_status if report is not None else "historical",
        "universe_degraded": report.universe_degraded if report is not None else False,
        "provider": report.provider if report is not None else "yahoo_finance_unofficial",
        "last_completed_session": report.last_completed_session if report is not None else None,
        "calendar_source": report.calendar_source if report is not None else "fallback_fixed_holidays",
    }


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    coordinator = ws.app.state.coordinator
    settings = ws.app.state.settings

    config = ScreenerFilterConfig(
        market=settings.default_market,
        pe_max=settings.default_pe_max,
        volume_min=settings.default_volume_min,
        rsi_min=settings.default_rsi_min,
    )
    active_task: asyncio.Task | None = None
    client_alive = True

    async def send_safe(payload: dict) -> bool:
        try:
            await ws.send_json(payload)
            return True
        except Exception:
            return False

    async def stream_market_scan() -> None:
        market = config.market
        state = coordinator.get_state(market)

        # If a validated snapshot already exists, push it immediately before rescanning
        if state.records_by_ticker:
            await send_safe(_build_ws_snapshot(state, config, settings.top_n_results))

        try:
            async for updated_state, _ in coordinator.scan_market_stream(market):
                if not client_alive:
                    return
                ok = await send_safe(
                    _build_ws_snapshot(updated_state, config, settings.top_n_results)
                )
                if not ok:
                    return
            # Emit final completed snapshot with full DataQualityReport metadata
            final_state = coordinator.get_state(market)
            await send_safe(
                _build_ws_snapshot(final_state, config, settings.top_n_results)
            )
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.error("WebSocket scan error for %s: %s", market, exc)
            await send_safe(
                {
                    "status": "error",
                    "message": "Market data scan failed. Please try again shortly.",
                }
            )

    active_task = asyncio.create_task(stream_market_scan())

    async def periodic_rescan() -> None:
        nonlocal active_task
        while client_alive:
            if active_task and not active_task.done():
                try:
                    await active_task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            await asyncio.sleep(settings.refresh_interval_s)
            if not client_alive:
                return
            active_task = asyncio.create_task(stream_market_scan())

    rescan_task = asyncio.create_task(periodic_rescan())

    try:
        while True:
            try:
                raw_text = await asyncio.wait_for(ws.receive_text(), timeout=60.0)
                if len(raw_text) > 8192:
                    await send_safe({"status": "error", "message": "Payload too large."})
                    continue

                msg = json.loads(raw_text)
                if not isinstance(msg, dict) or msg.get("type") != "update_filters":
                    continue

                prev_market = config.market
                merged = {**config.model_dump(), **{k: v for k, v in msg.items() if k != "type"}}
                try:
                    config = ScreenerFilterConfig.model_validate(merged)
                except ValidationError:
                    await send_safe(
                        {"status": "error", "message": "Invalid filter parameters."}
                    )
                    continue

                if config.market != prev_market or active_task is None:
                    if active_task and not active_task.done():
                        active_task.cancel()
                        try:
                            await active_task
                        except asyncio.CancelledError:
                            pass
                    active_task = asyncio.create_task(stream_market_scan())
                else:
                    state = coordinator.get_state(config.market)
                    await send_safe(_build_ws_snapshot(state, config, settings.top_n_results))

            except asyncio.TimeoutError:
                if not await send_safe({"type": "ping"}):
                    break
            except json.JSONDecodeError:
                await send_safe({"status": "error", "message": "Malformed JSON message."})
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected cleanly")
    finally:
        client_alive = False
        rescan_task.cancel()
        if active_task and not active_task.done():
            active_task.cancel()
