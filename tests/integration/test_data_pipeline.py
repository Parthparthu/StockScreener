"""Integration tests for provider -> validator -> coordinator -> SQLite -> FastAPI."""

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


class FakeMarketDataProvider(MarketDataProvider):
    provider_name = "fake_test_provider"
    is_exchange_authoritative = False
    limitations = "Deterministic test fixture provider"

    def fetch_batch_ohlcv(self, tickers, period="1y", interval="1d"):
        dates = pd.bdate_range(end="2026-12-22", periods=60)
        out = {}
        for idx, t in enumerate(tickers):
            if t == "BAD.NS":
                continue
            closes = np.linspace(100.0, 130.0 + idx, 60)
            vols = np.full(60, 10_000.0)
            vols[-1] = 32_000.0  # 3.2x volume spike on last completed bar
            out[t] = pd.DataFrame(
                {
                    "Open": closes - 0.5,
                    "High": closes + 1.0,
                    "Low": closes - 1.0,
                    "Close": closes,
                    "Volume": vols,
                },
                index=dates,
            )
        return out, []

    def fetch_batch_fundamentals(self, tickers, sector_map):
        now_dt = datetime.now(timezone.utc)
        out = {}
        for t in tickers:
            out[t] = FundamentalRecord(
                symbol=t,
                provider=self.provider_name,
                retrieved_at=now_dt,
                pe_ratio=12.5 if t != "NOPE.NS" else None,
                pe_status="positive" if t != "NOPE.NS" else "missing",
                market_cap=5_000_000_000,
                week52_high=140.0,
                week52_low=90.0,
                sector=sector_map.get(t, "Technology"),
                currency="INR",
                exchange="NSE",
            )
        return out, []


def test_full_milestone1_pipeline_and_api(tmp_path, monkeypatch):
    # Deterministic 3-ticker cached universe
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "nifty500.json").write_text('["GOOD.NS", "NOPE.NS", "BAD.NS"]')
    # Force cache read even with 3 tickers by patching _bundled or using >50 tickers
    tickers = [f"GOOD{i}.NS" for i in range(55)] + ["NOPE.NS", "BAD.NS"]
    (cache_dir / "nifty500.json").write_text(
        __import__("json").dumps(tickers), encoding="utf-8"
    )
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
        batch_size=30,
        refresh_interval_s=300,
    )
    app = create_app(settings=settings, provider=FakeMarketDataProvider())
    client = TestClient(app)

    # WebSocket streams validated scan and handles invalid filter gracefully
    with client.websocket_connect("/ws") as ws:
        msgs = []
        for _ in range(5):
            msg = ws.receive_json()
            msgs.append(msg)
            if msg.get("status") == "done":
                break

        final_msg = msgs[-1]
        assert final_msg["status"] == "done"
        assert final_msg["total_universe"] == 57
        assert "56 / 57 symbols successfully validated" in final_msg["coverage"]
        assert len(final_msg["results"]) == 20  # top 20 of 55 GOOD*.NS (NOPE & BAD excluded)

        # Invalid NaN filter rejected cleanly without killing connection
        ws.send_text('{"type": "update_filters", "pe_max": -5}')
        err_msg = ws.receive_json()
        assert err_msg["status"] == "error"

        # Valid filter update re-ranks immediately
        ws.send_json({"type": "update_filters", "market": "NSE", "pe_max": 25.0, "volume_min": 2.0, "rsi_min": 50.0})
        updated = ws.receive_json()
        assert updated["status"] == "done"
        assert len(updated["results"]) == 20

    # Health and data-quality endpoints reflect persisted SQLite + coordinator state
    health = client.get("/api/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["paper_only"] is True
    assert h_json["live_trading_enabled"] is False
    assert h_json["markets"]["NSE"]["successfully_validated"] == 56
    assert h_json["markets"]["NSE"]["failed_symbols"] == ["BAD.NS"]
    assert h_json["markets"]["NSE"]["missing_fundamentals"] == ["NOPE.NS"]

    dq = client.get("/api/data-quality")
    assert dq.status_code == 200
    dq_json = dq.json()
    assert len(dq_json["recent_runs"]) >= 1
