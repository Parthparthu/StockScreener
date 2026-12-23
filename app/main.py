"""
app/main.py
-----------
FastAPI application factory with centralized config, logging, SQLite
initialization, provider/coordinator wiring, and SPA static serving.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes_health import router as health_router
from app.api.routes_screener import router as screener_router
from app.config import Settings, get_settings
from app.data.coordinator import ScanCoordinator
from app.data.provider import MarketDataProvider
from app.data.universe import UniverseManager
from app.data.yahoo_provider import YahooFinanceProvider
from app.storage.db import Database


def configure_logging(settings: Settings) -> None:
    """Configure console and bounded rotating file logging."""
    root = logging.getLogger()
    if root.handlers:
        return
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s — %(message)s")
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        settings.log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root.setLevel(logging.INFO)
    root.addHandler(stream_handler)
    root.addHandler(file_handler)


def create_app(
    settings: Settings | None = None,
    provider: MarketDataProvider | None = None,
) -> FastAPI:
    """Build and wire the StockScreener FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg)

    database = Database(cfg.db_path)
    universe_manager = UniverseManager(
        cache_dir=cfg.cache_dir,
        ttl_seconds=cfg.universe_cache_ttl_s,
    )
    active_provider = provider or YahooFinanceProvider(
        cache_dir=cfg.cache_dir,
        request_timeout_s=cfg.request_timeout_s,
        max_retries=cfg.max_retries,
        retry_backoff_s=cfg.retry_backoff_s,
        max_retry_delay_s=cfg.max_retry_delay_s,
        info_cache_ttl_s=cfg.info_cache_ttl_s,
    )
    coordinator = ScanCoordinator(
        settings=cfg,
        provider=active_provider,
        universe_manager=universe_manager,
        database=database,
    )

    app = FastAPI(title=cfg.app_name, version=cfg.app_version)
    app.state.settings = cfg
    app.state.database = database
    app.state.universe_manager = universe_manager
    app.state.provider = active_provider
    app.state.coordinator = coordinator

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(screener_router)

    assets_dir = cfg.dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    async def root():
        index_path = cfg.dist_dir / "index.html"
        if not index_path.exists():
            return JSONResponse(
                status_code=503,
                content={"error": "Frontend build not found. Run 'npm run build' in frontend directory."},
            )
        return FileResponse(str(index_path), headers={"Cache-Control": "no-store"})

    @app.get("/favicon.svg")
    @app.get("/favicon.ico")
    async def favicon():
        path = cfg.dist_dir / "favicon.svg"
        if path.exists():
            return FileResponse(str(path), media_type="image/svg+xml")
        return JSONResponse(status_code=404, content={"error": "Not found"})

    @app.get("/icons.svg")
    async def icons():
        path = cfg.dist_dir / "icons.svg"
        if path.exists():
            return FileResponse(str(path), media_type="image/svg+xml")
        return JSONResponse(status_code=404, content={"error": "Not found"})

    return app


app = create_app()
