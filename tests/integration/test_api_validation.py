"""Integration tests for API/WebSocket input validation and safe error responses."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd

from app.api.schemas import FundamentalRecord
from app.config import Settings
from app.data.provider import MarketDataProvider
import app.data.universe as universe_mod
from app.main import create_app


class SimpleMockProvider(MarketDataProvider):
    provider_name = "mock_api_provider"
    is_exchange_authoritative = False
    limitations = "Mock fixture"

    def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
        dates = pd.bdate_range(end="2026-12-22", periods=30)
        closes = np.linspace(100.0, 110.0, 30)
        df = pd.DataFrame(
            {
                "Open": closes - 0.5,
                "High": closes + 1.0,
                "Low": closes - 1.0,
                "Close": closes,
                "Volume": np.full(30, 50_000.0),
            },
            index=dates,
        )
        return {t: df for t in tickers}, []

    def fetch_batch_fundamentals(self, tickers, sector_map):
        now_dt = datetime.now(timezone.utc)
        return (
            {
                t: FundamentalRecord(
                    symbol=t,
                    provider=self.provider_name,
                    retrieved_at=now_dt,
                    pe_ratio=15.0,
                    pe_status="positive",
                    currency="INR",
                )
                for t in tickers
            },
            [],
        )


def test_websocket_rejects_invalid_market_nan_inf_bounds_and_malformed_json(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    tickers = [f"T{i}.NS" for i in range(55)]
    (cache_dir / "nifty500.json").write_text(__import__("json").dumps(tickers), encoding="utf-8")
    monkeypatch.setattr(
        universe_mod.httpx,
        "get",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("offline")),
    )

    settings = Settings(
        cache_dir=cache_dir,
        db_path=tmp_path / "test.db",
        log_file=tmp_path / "test.log",
        dist_dir=tmp_path / "dist",
        batch_size=60,
        refresh_interval_s=300,
    )
    app = create_app(settings=settings, provider=SimpleMockProvider())
    client = TestClient(app)

    with client.websocket_connect("/ws") as ws:
        # Drain initial scan messages until done
        for _ in range(5):
            if ws.receive_json().get("status") == "done":
                break

        cases = [
            '{"type": "update_filters", "market": "BSE"}',
            '{"type": "update_filters", "pe_max": NaN}',
            '{"type": "update_filters", "volume_min": Infinity}',
            '{"type": "update_filters", "rsi_min": 500}',
            '{"type": "update_filters", "sort_by": "drop_table"}',
            '{"type": "update_filters", "sort_order": "random"}',
            '{not valid json',
        ]
        for raw in cases:
            ws.send_text(raw)
            resp = ws.receive_json()
            assert resp["status"] == "error"
            msg = resp["message"].lower()
            assert "traceback" not in msg
            assert "c:\\" not in msg
