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
from fastapi.middleware.cors import CORSMiddleware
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://parthparthu.github.io",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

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
    return FileResponse(
        str(index_path),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/favicon.svg")
@app.get("/favicon.ico")
async def favicon():
    path = DIST_DIR / "favicon.svg"
    if path.exists():
        return FileResponse(str(path), media_type="image/svg+xml")
    return {"error": "Not found"}


@app.get("/icons.svg")
async def icons():
    path = DIST_DIR / "icons.svg"
    if path.exists():
        return FileResponse(str(path), media_type="image/svg+xml")
    return {"error": "Not found"}


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)

    filters = dict(DEFAULT_FILTERS)
    raw_by_ticker: dict[str, dict] = {}
    active_market: str = filters["market"]
    total_universe: int = 0
    total_scanned: int = 0
    scan_status: str = "idle"
    scan_task: asyncio.Task | None = None

    def build_ranked_results() -> list[dict]:
        all_raw = list(raw_by_ticker.values())
        filtered = apply_filters(
            all_raw,
            pe_max=filters["pe_max"],
            volume_min=filters["volume_min"],
            rsi_min=filters["rsi_min"],
        )
        return rank_stocks(
            filtered,
            sort_by=filters["sort_by"],
            sort_order=filters["sort_order"],
        )

    async def send_current_snapshot():
        progress = round(min(total_scanned / total_universe, 1.0), 3) if total_universe else 0.0
        await manager.send(ws, {
            "status": scan_status,
            "progress": progress,
            "total_scanned": total_scanned,
            "total_universe": total_universe,
            "market": active_market,
            "results": build_ranked_results(),
        })

    async def run_scan(clear_existing: bool = True):
        """Execute a full scan and push results over the WebSocket."""
        nonlocal total_universe, total_scanned, scan_status

        market = filters.get("market", "NSE")
        if clear_existing:
            raw_by_ticker.clear()

        try:
            if market == "NSE":
                tickers = await asyncio.to_thread(get_nifty500_tickers)
            else:
                tickers = await asyncio.to_thread(get_sp500_tickers)
        except Exception as exc:
            logger.error("Failed to load ticker universe: %s", exc)
            scan_status = "error"
            await manager.send(ws, {"status": "error", "message": str(exc)})
            return

        total_universe = len(tickers)
        total_scanned = 0
        scan_status = "scanning"
        logger.info("Starting scan: %s — %d tickers", market, total_universe)

        # Send initial scanning status
        await send_current_snapshot()

        # Stream batches
        try:
            async for batch, scanned in scan_universe(tickers, filters):
                if ws not in manager.active:
                    return
                for item in batch:
                    raw_by_ticker[item["ticker"]] = item
                total_scanned = scanned
                scan_status = "scanning"
                await send_current_snapshot()

        except asyncio.CancelledError:
            logger.info("Scan cancelled")
            return
        except Exception as exc:
            logger.error("Scan error: %s", exc, exc_info=True)
            scan_status = "error"
            await manager.send(ws, {"status": "error", "message": str(exc)})
            return

        scan_status = "done"
        total_scanned = total_universe
        ranked = build_ranked_results()
        await manager.send(ws, {
            "status": "done",
            "progress": 1.0,
            "total_scanned": total_scanned,
            "total_universe": total_universe,
            "market": market,
            "results": ranked,
        })
        logger.info(
            "Scan done: %d usable tickers, top %d ranked",
            len(raw_by_ticker), len(ranked),
        )

    # Start initial scan
    scan_task = asyncio.create_task(run_scan(clear_existing=True))

    # Schedule periodic rescan AFTER the current scan finishes + REFRESH_INTERVAL
    async def periodic_rescan():
        nonlocal scan_task
        while True:
            if scan_task and not scan_task.done():
                try:
                    await scan_task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            await asyncio.sleep(REFRESH_INTERVAL)
            if ws not in manager.active:
                return
            scan_task = asyncio.create_task(run_scan(clear_existing=False))

    rescan_task = asyncio.create_task(periodic_rescan())

    try:
        # Listen for filter update messages from client
        while True:
            try:
                data = await asyncio.wait_for(ws.receive_text(), timeout=60)
                msg = json.loads(data)
                if msg.get("type") == "update_filters":
                    prev_market = active_market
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

                    market_changed = filters["market"] != prev_market
                    if market_changed or scan_status == "error" or scan_task is None:
                        active_market = filters["market"]
                        if scan_task and not scan_task.done():
                            scan_task.cancel()
                            try:
                                await scan_task
                            except asyncio.CancelledError:
                                pass
                        scan_task = asyncio.create_task(run_scan(clear_existing=True))
                    else:
                        # Re-filter and re-rank cached/in-progress raw data immediately
                        await send_current_snapshot()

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
