"""
main.py
-------
Backwards-compatible ASGI entrypoint for StockScreener.
Application factory and modules live under `app/`.
"""

from __future__ import annotations

import uvicorn

from app.config import get_settings
from app.main import app, create_app

__all__ = ["app", "create_app"]

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
    )
