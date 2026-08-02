"""
main.py
-------
FastAPI application entry point for the Stock Screener.

Endpoints:
  GET  /          → serves static/index.html
  GET  /static/*  → static assets (CSS, JS)
  WS   /ws        → WebSocket: real-time scan results + filter updates

WebSocket protocol (server → client):
  {
    "status":        "idle" | "scanning" | "done" | "error",
    "progress":      0.0–1.0,
    "total_scanned": <int>,
    "total_universe":<int>,
    "market":        "NSE" | "NYSE",
    "results":       [ { ticker, price, pe_ratio, volume_ratio, rsi,
                         day_change_pct, market_cap, week52_high, week52_low,
                         sector, rank } ]
  }

WebSocket protocol (client → server):
  {
    "type":       "update_filters",
    "market":     "NSE" | "NYSE",
    "pe_max":     <float>,
    "volume_min": <float>,
    "rsi_min":    <float>,
    "sort_by":    "volume_ratio" | "rsi" | "pe_ratio" | "day_change_pct" | "market_cap" | "price",
    "sort_order": "desc" | "asc"
  }
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from screener.fetcher import scan_universe
from screener.filters import apply_filters, rank_stocks
from screener.universe import get_nifty500_tickers, get_sp500_tickers

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("screener.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
DIST_DIR = BASE_DIR / "frontend" / "dist"

app = FastAPI(title="Stock Screener", version="1.0.0")

# Only mount /assets if the directory exists (prevents crash before first npm run build)
assets_dir = DIST_DIR / "assets"
if assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

# Also mount vite.svg or other public assets if needed
# We will just serve index.html for root, and anything else will 404 or be handled

# ---------------------------------------------------------------------------
# Default filter config
# ---------------------------------------------------------------------------
DEFAULT_FILTERS = {
    "market": "NSE",
    "pe_max": 20.0,
    "volume_min": 2.0,
    "rsi_min": 50.0,
    "sort_by": "volume_ratio",
    "sort_order": "desc",
}

REFRESH_INTERVAL = 30  # seconds between automatic rescans

# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------

class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
        logger.info("WebSocket connected (total: %d)", len(self.active))

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)
        logger.info("WebSocket disconnected (total: %d)", len(self.active))

    async def send(self, ws: WebSocket, data: dict):
        try:
            await ws.send_json(data)
        except Exception:
            self.disconnect(ws)


manager = ConnectionManager()

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    index_path = DIST_DIR / "index.html"
    if not index_path.exists():
        return {"error": "Frontend build not found. Run 'npm run build' in frontend directory."}
    return FileResponse(str(index_path))


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)

    filters = dict(DEFAULT_FILTERS)
    scan_task: asyncio.Task | None = None

    async def run_scan():
        """Execute a full scan and push results over the WebSocket."""
        nonlocal filters

        market = filters.get("market", "NSE")
        try:
            if market == "NSE":
                tickers = get_nifty500_tickers()
            else:
                tickers = get_sp500_tickers()
        except Exception as exc:
            logger.error("Failed to load ticker universe: %s", exc)
            await manager.send(ws, {"status": "error", "message": str(exc)})
            return

        total = len(tickers)
        logger.info("Starting scan: %s — %d tickers", market, total)

        # Accumulated raw results across batches
        all_raw: list[dict] = []

        # Progress callback (called from executor thread → schedule coroutine)
        _loop = asyncio.get_event_loop()

        def on_progress(fraction: float, scanned: int, total_t: int):
            filtered = apply_filters(
                all_raw,
                pe_max=filters["pe_max"],
                volume_min=filters["volume_min"],
                rsi_min=filters["rsi_min"],
            )
            ranked = rank_stocks(
                filtered,
                sort_by=filters["sort_by"],
                sort_order=filters["sort_order"],
            )
            payload = {
                "status": "scanning",
                "progress": round(fraction, 3),
                "total_scanned": scanned,
                "total_universe": total_t,
                "market": market,
                "results": ranked,
            }
            asyncio.run_coroutine_threadsafe(
                manager.send(ws, payload), _loop
            )

        # Send initial scanning status
        await manager.send(ws, {
            "status": "scanning",
            "progress": 0.0,
            "total_scanned": 0,
            "total_universe": total,
            "market": market,
            "results": [],
        })

        # Stream batches
        try:
            async for batch in scan_universe(tickers, filters, on_progress):
                all_raw.extend(batch)

                filtered = apply_filters(
                    all_raw,
                    pe_max=filters["pe_max"],
                    volume_min=filters["volume_min"],
                    rsi_min=filters["rsi_min"],
                )
                ranked = rank_stocks(
                    filtered,
                    sort_by=filters["sort_by"],
                    sort_order=filters["sort_order"],
                )
                fraction = min(len(all_raw) / total, 1.0)
                await manager.send(ws, {
                    "status": "scanning",
                    "progress": round(fraction, 3),
                    "total_scanned": len(all_raw),
                    "total_universe": total,
                    "market": market,
                    "results": ranked,
                })

        except asyncio.CancelledError:
            logger.info("Scan cancelled")
            return
        except Exception as exc:
            logger.error("Scan error: %s", exc, exc_info=True)
            await manager.send(ws, {"status": "error", "message": str(exc)})
            return

        # Final result push
        filtered = apply_filters(
            all_raw,
            pe_max=filters["pe_max"],
            volume_min=filters["volume_min"],
            rsi_min=filters["rsi_min"],
        )
        ranked = rank_stocks(
            filtered,
            sort_by=filters["sort_by"],
            sort_order=filters["sort_order"],
        )
        await manager.send(ws, {
            "status": "done",
            "progress": 1.0,
            "total_scanned": len(all_raw),
            "total_universe": total,
            "market": market,
            "results": ranked,
        })
        logger.info(
            "Scan done: %d total, %d passed filters, top %d ranked",
            len(all_raw), len(filtered), len(ranked),
        )

    # Start initial scan
    scan_task = asyncio.create_task(run_scan())

    # Schedule periodic rescan every REFRESH_INTERVAL seconds
    async def periodic_rescan():
        while True:
            await asyncio.sleep(REFRESH_INTERVAL)
            nonlocal scan_task
            if scan_task and not scan_task.done():
                scan_task.cancel()
                try:
                    await scan_task
                except asyncio.CancelledError:
                    pass
            scan_task = asyncio.create_task(run_scan())

    rescan_task = asyncio.create_task(periodic_rescan())

    try:
        # Listen for filter update messages from client
        while True:
            try:
                data = await asyncio.wait_for(ws.receive_text(), timeout=60)
                msg = json.loads(data)
                if msg.get("type") == "update_filters":
                    # Update filter state
                    if "market" in msg:
                        filters["market"] = msg["market"]
                    if "pe_max" in msg:
                        filters["pe_max"] = float(msg["pe_max"])
                    if "volume_min" in msg:
                        filters["volume_min"] = float(msg["volume_min"])
                    if "rsi_min" in msg:
                        filters["rsi_min"] = float(msg["rsi_min"])
                    if "sort_by" in msg:
                        filters["sort_by"] = msg["sort_by"]
                    if "sort_order" in msg:
                        filters["sort_order"] = msg["sort_order"]
                    logger.info("Filters updated: %s", filters)

                    # Cancel current scan and restart with new filters
                    if scan_task and not scan_task.done():
                        scan_task.cancel()
                        try:
                            await scan_task
                        except asyncio.CancelledError:
                            pass
                    scan_task = asyncio.create_task(run_scan())

            except asyncio.TimeoutError:
                # Send a heartbeat ping to keep the connection alive
                try:
                    await ws.send_json({"type": "ping"})
                except Exception:
                    break

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected cleanly")
    except Exception as exc:
        logger.error("WebSocket error: %s", exc)
    finally:
        rescan_task.cancel()
        if scan_task and not scan_task.done():
            scan_task.cancel()
        manager.disconnect(ws)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8080,
        reload=False,
        log_level="info",
    )
