"""Unit tests for app.data.universe."""

from __future__ import annotations

import app.data.universe as universe_mod
from app.data.universe import UniverseManager


def test_universe_degraded_fallback_never_silent(tmp_path, monkeypatch):
    def always_fail(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(universe_mod.httpx, "get", always_fail)

    mgr = UniverseManager(cache_dir=tmp_path, ttl_seconds=3600)
    res_nse = mgr.load_universe("NSE")
    res_nyse = mgr.load_universe("NYSE")

    assert res_nse.degraded is True
    assert res_nse.count == 50
    assert res_nse.expected_count == 500
    assert "fallback" in res_nse.source
    assert "survivorship" in res_nse.survivorship_note.lower()

    assert res_nyse.degraded is True
    assert res_nyse.count == 50
    assert res_nyse.expected_count == 500


def test_universe_atomic_cache_roundtrip(tmp_path):
    mgr = UniverseManager(cache_dir=tmp_path, ttl_seconds=3600)
    tickers = [f"SYM{i}.NS" for i in range(120)]
    mgr._atomic_write_json(mgr._nifty_cache, tickers)
    mgr._update_sector_cache({"SYM0.NS": "IT"})

    res = mgr.load_universe("NSE")
    assert res.degraded is False
    assert res.count == 120
    assert res.source == "cache:nifty500.json"
    assert res.sector_map.get("SYM0.NS") == "IT"
