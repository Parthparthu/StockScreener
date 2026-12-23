"""Unit tests for YahooFinanceProvider with mocked network responses (zero live calls)."""

from __future__ import annotations

from unittest.mock import MagicMock

import app.data.yahoo_provider as yp_mod
from app.data.yahoo_provider import YahooFinanceProvider


def _make_provider() -> YahooFinanceProvider:
    return YahooFinanceProvider(
        cache_dir=None,
        request_timeout_s=5.0,
        max_retries=2,
        retry_backoff_s=0.01,
        info_cache_ttl_s=60,
    )


def _mock_response(status_code: int, json_payload=None, raise_json: bool = False):
    resp = MagicMock()
    resp.status_code = status_code
    if raise_json:
        resp.json.side_effect = ValueError("invalid json")
    else:
        resp.json.return_value = json_payload
    if status_code >= 400:
        resp.raise_for_status.side_effect = RuntimeError(f"HTTP {status_code}")
    else:
        resp.raise_for_status.return_value = None
    return resp


def test_fetch_batch_ohlcv_handles_timeout_with_bounded_retries(monkeypatch):
    calls = []
    sleeps = []

    def fake_download(*args, **kwargs):
        calls.append(kwargs.get("timeout"))
        raise TimeoutError("timed out")

    monkeypatch.setattr(yp_mod.yf, "download", fake_download)
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    data, errors = provider.fetch_batch_ohlcv(["RELIANCE.NS"])

    assert data == {}
    assert len(calls) == 3  # 1 initial + 2 retries
    assert len(sleeps) == 2
    assert len(errors) == 1
    assert "TimeoutError" in errors[0]


def test_fetch_batch_fundamentals_handles_429_and_recovers(monkeypatch):
    sleeps = []
    session = MagicMock()
    session.get.side_effect = [
        _mock_response(429),
        _mock_response(
            200,
            {
                "quoteResponse": {
                    "result": [
                        {
                            "symbol": "TCS.NS",
                            "trailingPE": 25.4,
                            "marketCap": 1_000_000,
                            "currency": "INR",
                            "exchange": "NSI",
                        }
                    ]
                }
            },
        ),
    ]
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    records, errors = provider.fetch_batch_fundamentals(["TCS.NS"], {"TCS.NS": "IT"})
    assert errors == []
    assert len(sleeps) == 1
    assert records["TCS.NS"].pe_ratio == 25.4
    assert records["TCS.NS"].pe_status == "positive"
    assert records["TCS.NS"].fetch_failed is False


def test_fetch_batch_fundamentals_handles_5xx_exhaustion(monkeypatch):
    sleeps = []
    session = MagicMock()
    session.get.return_value = _mock_response(503)
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    records, errors = provider.fetch_batch_fundamentals(["INFY.NS"], {"INFY.NS": "IT"})
    assert len(sleeps) == 2
    assert len(errors) == 1
    assert "503" in errors[0]
    assert records["INFY.NS"].pe_ratio is None
    assert records["INFY.NS"].pe_status == "missing"
    assert records["INFY.NS"].fetch_failed is True


def test_fetch_batch_fundamentals_handles_malformed_payload(monkeypatch):
    session = MagicMock()
    session.get.return_value = _mock_response(200, {"unexpected": "shape"})
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: None)

    provider = _make_provider()
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    records, errors = provider.fetch_batch_fundamentals(["SBIN.NS"], {})
    assert len(errors) == 1
    assert "Malformed" in errors[0]
    assert records["SBIN.NS"].pe_ratio is None
    assert records["SBIN.NS"].fetch_failed is True


def test_fetch_latest_quotes_returns_delayed_quote(monkeypatch):
    session = MagicMock()
    session.get.return_value = _mock_response(
        200,
        {
            "quoteResponse": {
                "result": [
                    {
                        "symbol": "AAPL",
                        "regularMarketPrice": 210.5,
                        "regularMarketVolume": 50_000_000,
                        "regularMarketTime": 1_700_000_000,
                        "currency": "USD",
                        "exchange": "NMS",
                    }
                ]
            }
        },
    )

    provider = _make_provider()
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    quotes, errors = provider.fetch_latest_quotes(["AAPL", "MISSING"])
    assert errors == []
    assert quotes["AAPL"].price == 210.5
    assert quotes["AAPL"].is_delayed is True
    assert quotes["AAPL"].fetch_failed is False
    assert quotes["MISSING"].price is None
    assert quotes["MISSING"].error_reason == "symbol_not_returned_by_provider"


def test_fetch_batch_fundamentals_does_not_retry_non_retryable_4xx(monkeypatch):
    for status_code in (400, 403, 404):
        sleeps = []
        session = MagicMock()
        session.get.return_value = _mock_response(status_code)
        monkeypatch.setattr(yp_mod.time, "sleep", lambda s, _s=sleeps: _s.append(s))

        provider = _make_provider()
        provider._quote_session = session
        provider._quote_crumb = "test-crumb"

        records, errors = provider.fetch_batch_fundamentals(["BAD.NS"], {})
        assert session.get.call_count == 1  # zero retries
        assert sleeps == []
        assert len(errors) == 1
        assert str(status_code) in errors[0]
        assert "non-retryable" in errors[0]
        assert records["BAD.NS"].pe_ratio is None
        assert records["BAD.NS"].fetch_failed is True


def test_fetch_batch_fundamentals_does_not_retry_malformed_json(monkeypatch):
    sleeps = []
    session = MagicMock()
    session.get.return_value = _mock_response(200, raise_json=True)
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    records, errors = provider.fetch_batch_fundamentals(["BADJSON.NS"], {})
    assert session.get.call_count == 1  # zero retries
    assert sleeps == []
    assert len(errors) == 1
    assert "non-retryable" in errors[0]
    assert records["BADJSON.NS"].fetch_failed is True


def test_fetch_batch_ohlcv_does_not_retry_malformed_value_error(monkeypatch):
    calls = []
    sleeps = []

    def bad_download(*args, **kwargs):
        calls.append(1)
        raise ValueError("malformed csv")

    monkeypatch.setattr(yp_mod.yf, "download", bad_download)
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    data, errors = provider.fetch_batch_ohlcv(["RELIANCE.NS"])
    assert data == {}
    assert len(calls) == 1  # zero retries
    assert sleeps == []
    assert len(errors) == 1
    assert "non-retryable" in errors[0]


def test_retry_delay_capped_including_jitter(monkeypatch):
    from pydantic import ValidationError
    import pytest
    from app.config import Settings

    sleeps = []
    monkeypatch.setattr(yp_mod.random, "uniform", lambda a, b: b)  # force worst-case jitter
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = YahooFinanceProvider(
        cache_dir=None,
        request_timeout_s=5.0,
        max_retries=5,
        retry_backoff_s=10.0,
        max_retry_delay_s=2.5,
    )
    session = MagicMock()
    session.get.return_value = _mock_response(503)
    provider._quote_session = session
    provider._quote_crumb = "test-crumb"

    provider.fetch_batch_fundamentals(["SLOW.NS"], {})
    assert len(sleeps) == 5
    assert all(s <= 2.5 for s in sleeps)

    # Config rejects excessive per-retry delay cap
    with pytest.raises(ValidationError):
        Settings(max_retry_delay_s=120.0)


def test_crumb_refresh_does_not_retry_permanent_4xx(monkeypatch):
    for status_code in (400, 403, 404):
        sleeps = []
        session = MagicMock()
        resp = _mock_response(status_code)
        resp.text = ""
        session.get.return_value = resp

        monkeypatch.setattr(yp_mod.c_requests, "Session", lambda impersonate="chrome", _s=session: _s)
        monkeypatch.setattr(yp_mod.time, "sleep", lambda s, _sl=sleeps: _sl.append(s))

        provider = _make_provider()
        records, errors = provider.fetch_batch_fundamentals(["TCS.NS"], {})
        assert session.get.call_count == 1  # zero retries on permanent 4xx
        assert sleeps == []
        assert len(errors) == 1
        assert str(status_code) in errors[0]
        assert "non-retryable" in errors[0]
        assert records["TCS.NS"].fetch_failed is True


def test_crumb_refresh_retries_transient_429_and_5xx(monkeypatch):
    for transient_code in (429, 503):
        sleeps = []
        session = MagicMock()
        fail_resp = _mock_response(transient_code)
        fail_resp.text = ""

        crumb_resp = _mock_response(200)
        crumb_resp.text = '{"crumb":"abc123"}'

        quote_resp = _mock_response(
            200,
            {
                "quoteResponse": {
                    "result": [
                        {
                            "symbol": "INFY.NS",
                            "trailingPE": 22.0,
                            "currency": "INR",
                        }
                    ]
                }
            },
        )
        session.get.side_effect = [fail_resp, crumb_resp, quote_resp]

        monkeypatch.setattr(yp_mod.c_requests, "Session", lambda impersonate="chrome", _s=session: _s)
        monkeypatch.setattr(yp_mod.time, "sleep", lambda s, _sl=sleeps: _sl.append(s))

        provider = _make_provider()
        records, errors = provider.fetch_batch_fundamentals(["INFY.NS"], {})
        assert errors == []
        assert len(sleeps) == 1
        assert records["INFY.NS"].pe_ratio == 22.0
        assert records["INFY.NS"].fetch_failed is False


def test_crumb_refresh_retries_timeout(monkeypatch):
    sleeps = []
    session = MagicMock()
    session.get.side_effect = TimeoutError("crumb timeout")

    monkeypatch.setattr(yp_mod.c_requests, "Session", lambda impersonate="chrome", _s=session: _s)
    monkeypatch.setattr(yp_mod.time, "sleep", lambda s: sleeps.append(s))

    provider = _make_provider()
    records, errors = provider.fetch_batch_fundamentals(["RELIANCE.NS"], {})
    assert session.get.call_count == 3  # 1 initial + 2 retries
    assert len(sleeps) == 2
    assert len(errors) == 1
    assert "TimeoutError" in errors[0]
    assert records["RELIANCE.NS"].fetch_failed is True
