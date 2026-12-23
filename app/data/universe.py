"""
app/data/universe.py
--------------------
Thread-safe, atomically cached universe loader for NSE Nifty 500 and US S&P 500.
Never silently degrades from 500 to 50 tickers without flagging degraded=True.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import StringIO
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time

import httpx
import pandas as pd

from app.api.schemas import MarketCode

logger = logging.getLogger(__name__)

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}
_WIKI_HEADERS = {
    "User-Agent": "StockScreener/1.1 (https://github.com/Parthparthu/StockScreener)"
}

NIFTY500_WIKI_URL = "https://en.wikipedia.org/wiki/NIFTY_500"
NIFTY500_NSE_CSV = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
SP500_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
SP500_GITHUB_CSV = (
    "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
)

SURVIVORSHIP_NOTE = (
    "Current constituent list only (no point-in-time historical membership). "
    "Historical studies carry survivorship bias."
)


@dataclass
class UniverseResult:
    """Loaded ticker universe with provenance and degradation metadata."""

    market: MarketCode
    tickers: list[str]
    sector_map: dict[str, str] = field(default_factory=dict)
    source: str = "unknown"
    degraded: bool = False
    expected_count: int | None = None
    survivorship_note: str = SURVIVORSHIP_NOTE
    fetched_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def count(self) -> int:
        return len(self.tickers)


def _bundled_nifty50_fallback() -> list[str]:
    nifty50 = [
        "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
        "HINDUNILVR", "SBIN", "BAJFINANCE", "BHARTIARTL", "ITC",
        "KOTAKBANK", "LT", "HCLTECH", "AXISBANK", "ASIANPAINT",
        "MARUTI", "SUNPHARMA", "TITAN", "ULTRACEMCO", "NESTLEIND",
        "WIPRO", "POWERGRID", "NTPC", "ONGC", "TECHM",
        "TATAMOTORS", "TATASTEEL", "JSWSTEEL", "ADANIPORTS", "COALINDIA",
        "BAJAJFINSV", "BPCL", "GRASIM", "HINDALCO", "INDUSINDBK",
        "M&M", "BRITANNIA", "CIPLA", "DIVISLAB", "DRREDDY",
        "EICHERMOT", "APOLLOHOSP", "BAJAJ-AUTO", "SHRIRAMFIN", "TATACONSUM",
        "LTIM", "HDFCLIFE", "SBILIFE", "HEROMOTOCO", "UPL",
    ]
    return [f"{s}.NS" for s in nifty50]


def _bundled_sp50_fallback() -> list[str]:
    return [
        "AAPL", "MSFT", "NVDA", "AMZN", "META",
        "GOOGL", "GOOG", "TSLA", "BRK-B", "UNH",
        "LLY", "JPM", "V", "AVGO", "XOM",
        "PG", "MA", "HD", "COST", "JNJ",
        "MRK", "ABBV", "CVX", "CRM", "NFLX",
        "AMD", "BAC", "WMT", "KO", "PEP",
        "TMO", "ACN", "MCD", "CSCO", "ADBE",
        "ABT", "DHR", "NKE", "TXN", "AMGN",
        "PM", "NEE", "ORCL", "IBM", "LIN",
        "RTX", "UPS", "GE", "CAT", "HON",
    ]


class UniverseManager:
    """Loads, atomically caches, and reports provenance for equity universes."""

    def __init__(self, cache_dir: Path, ttl_seconds: int = 86400, timeout_s: float = 30.0):
        self.cache_dir = cache_dir
        self.ttl_seconds = ttl_seconds
        self.timeout_s = timeout_s
        self._lock = threading.Lock()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._nifty_cache = self.cache_dir / "nifty500.json"
        self._sp500_cache = self.cache_dir / "sp500.json"
        self._sectors_cache = self.cache_dir / "sectors.json"

    def _is_fresh(self, path: Path) -> bool:
        if not path.exists():
            return False
        return (time.time() - path.stat().st_mtime) < self.ttl_seconds

    def _atomic_write_json(self, path: Path, data: object) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.cache_dir), prefix=".tmp_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def get_sector_map(self) -> dict[str, str]:
        with self._lock:
            if self._sectors_cache.exists():
                try:
                    data = json.loads(self._sectors_cache.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        return data
                except Exception as exc:
                    logger.warning("Failed to read sector cache: %s", exc)
        return {}

    def _update_sector_cache(self, new_sectors: dict[str, str]) -> dict[str, str]:
        with self._lock:
            existing: dict[str, str] = {}
            if self._sectors_cache.exists():
                try:
                    loaded = json.loads(self._sectors_cache.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        existing = loaded
                except Exception:
                    existing = {}
            existing.update(new_sectors)
            if new_sectors:
                self._atomic_write_json(self._sectors_cache, existing)
            return existing

    def load_universe(self, market: MarketCode) -> UniverseResult:
        """Load ticker list and sector map for NSE or NYSE."""
        if market == "NSE":
            return self._load_nifty500()
        if market == "NYSE":
            return self._load_sp500()
        raise ValueError(f"Unsupported market: {market}")

    def _load_nifty500(self) -> UniverseResult:
        with self._lock:
            if self._is_fresh(self._nifty_cache):
                try:
                    tickers = json.loads(self._nifty_cache.read_text(encoding="utf-8"))
                    if isinstance(tickers, list) and len(tickers) > 50:
                        return UniverseResult(
                            market="NSE",
                            tickers=tickers,
                            sector_map=self._read_sector_map_unlocked(),
                            source="cache:nifty500.json",
                            degraded=False,
                        )
                except Exception as exc:
                    logger.warning("Failed to read Nifty 500 cache: %s", exc)

        tickers: list[str] = []
        sectors: dict[str, str] = {}
        source = ""

        try:
            resp = httpx.get(
                NIFTY500_NSE_CSV,
                headers=_BROWSER_HEADERS,
                timeout=self.timeout_s,
                follow_redirects=True,
            )
            resp.raise_for_status()
            df = pd.read_csv(StringIO(resp.text))
            symbol_col = next((c for c in df.columns if "symbol" in c.lower()), None)
            if symbol_col:
                tickers = [f"{str(s).strip()}.NS" for s in df[symbol_col].dropna().tolist()]
                industry_col = next(
                    (c for c in df.columns if "industry" in c.lower() or "sector" in c.lower()),
                    None,
                )
                if industry_col:
                    sectors = {
                        f"{str(row[symbol_col]).strip()}.NS": str(row[industry_col]).strip()
                        for _, row in df.iterrows()
                        if pd.notna(row[symbol_col]) and pd.notna(row[industry_col])
                    }
                source = "nse_india_csv"
        except Exception as exc:
            logger.warning("NSE CSV fetch failed: %s", exc)

        if not tickers:
            try:
                resp = httpx.get(
                    NIFTY500_WIKI_URL,
                    headers=_WIKI_HEADERS,
                    timeout=self.timeout_s,
                    follow_redirects=True,
                )
                resp.raise_for_status()
                tables = pd.read_html(StringIO(resp.text), match="Symbol")
                for tbl in tables:
                    symbol_col = next(
                        (c for c in tbl.columns if "symbol" in str(c).lower()), None
                    )
                    if symbol_col and len(tbl) > 100:
                        tickers = [f"{str(s).strip()}.NS" for s in tbl[symbol_col].dropna().tolist()]
                        source = "wikipedia_nifty500"
                        break
            except Exception as exc:
                logger.warning("Nifty 500 Wikipedia fetch failed: %s", exc)

        if tickers:
            with self._lock:
                self._atomic_write_json(self._nifty_cache, tickers)
            sector_map = self._update_sector_cache(sectors)
            return UniverseResult(
                market="NSE",
                tickers=tickers,
                sector_map=sector_map,
                source=source,
                degraded=False,
            )

        fallback = _bundled_nifty50_fallback()
        logger.warning("Using degraded Nifty 50 fallback (%d tickers)", len(fallback))
        return UniverseResult(
            market="NSE",
            tickers=fallback,
            sector_map=self.get_sector_map(),
            source="bundled_fallback_nifty50",
            degraded=True,
            expected_count=500,
        )

    def _load_sp500(self) -> UniverseResult:
        with self._lock:
            if self._is_fresh(self._sp500_cache):
                try:
                    tickers = json.loads(self._sp500_cache.read_text(encoding="utf-8"))
                    if isinstance(tickers, list) and len(tickers) > 50:
                        return UniverseResult(
                            market="NYSE",
                            tickers=tickers,
                            sector_map=self._read_sector_map_unlocked(),
                            source="cache:sp500.json",
                            degraded=False,
                        )
                except Exception as exc:
                    logger.warning("Failed to read S&P 500 cache: %s", exc)

        tickers: list[str] = []
        sectors: dict[str, str] = {}
        source = ""

        try:
            resp = httpx.get(
                SP500_WIKI_URL,
                headers=_WIKI_HEADERS,
                timeout=self.timeout_s,
                follow_redirects=True,
            )
            resp.raise_for_status()
            tables = pd.read_html(StringIO(resp.text), match="Symbol")
            for tbl in tables:
                symbol_col = next(
                    (c for c in tbl.columns if "symbol" in str(c).lower()), None
                )
                if symbol_col and len(tbl) > 400:
                    tickers = [
                        str(s).strip().replace(".", "-")
                        for s in tbl[symbol_col].dropna().tolist()
                    ]
                    sector_col = next(
                        (c for c in tbl.columns if "sector" in str(c).lower()), None
                    )
                    if sector_col:
                        sectors = {
                            str(row[symbol_col]).strip().replace(".", "-"): str(row[sector_col]).strip()
                            for _, row in tbl.iterrows()
                            if pd.notna(row[symbol_col]) and pd.notna(row[sector_col])
                        }
                    source = "wikipedia_sp500"
                    break
        except Exception as exc:
            logger.warning("S&P 500 Wikipedia fetch failed: %s", exc)

        if not tickers:
            try:
                resp = httpx.get(
                    SP500_GITHUB_CSV,
                    timeout=self.timeout_s,
                    follow_redirects=True,
                )
                resp.raise_for_status()
                df = pd.read_csv(StringIO(resp.text))
                symbol_col = next(
                    (c for c in df.columns if "symbol" in str(c).lower()), None
                )
                if symbol_col and len(df) > 400:
                    tickers = [
                        str(s).strip().replace(".", "-")
                        for s in df[symbol_col].dropna().tolist()
                    ]
                    sector_col = next(
                        (c for c in df.columns if "sector" in str(c).lower()), None
                    )
                    if sector_col:
                        sectors = {
                            str(row[symbol_col]).strip().replace(".", "-"): str(row[sector_col]).strip()
                            for _, row in df.iterrows()
                            if pd.notna(row[symbol_col]) and pd.notna(row[sector_col])
                        }
                    source = "github_sp500_csv"
            except Exception as exc:
                logger.warning("S&P 500 GitHub CSV fetch failed: %s", exc)

        if tickers:
            with self._lock:
                self._atomic_write_json(self._sp500_cache, tickers)
            sector_map = self._update_sector_cache(sectors)
            return UniverseResult(
                market="NYSE",
                tickers=tickers,
                sector_map=sector_map,
                source=source,
                degraded=False,
            )

        fallback = _bundled_sp50_fallback()
        logger.warning("Using degraded S&P 50 fallback (%d tickers)", len(fallback))
        return UniverseResult(
            market="NYSE",
            tickers=fallback,
            sector_map=self.get_sector_map(),
            source="bundled_fallback_sp50",
            degraded=True,
            expected_count=500,
        )

    def _read_sector_map_unlocked(self) -> dict[str, str]:
        if self._sectors_cache.exists():
            try:
                loaded = json.loads(self._sectors_cache.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return loaded
            except Exception:
                pass
        return {}
