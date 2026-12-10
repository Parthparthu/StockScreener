"""
screener/universe.py
--------------------
Loads and caches the Nifty 500 (NSE India) and S&P 500 (NYSE/US) ticker universes.

Caching strategy:
  - Cache files stored in  <project_root>/cache/
  - Cache is valid for 24 hours; fetched fresh after that.
  - Falls back to bundled CSV if network fetch fails.
"""

from io import StringIO
import json
import logging
import time
from pathlib import Path

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}
_WIKI_HEADERS = {
    "User-Agent": "StockScreener/1.0 (https://github.com/Parthparthu/StockScreener)"
}

CACHE_DIR = Path(__file__).parent.parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)

CACHE_TTL_SECONDS = 24 * 3600  # 24 hours

DHAN_SCRIP_MASTER_URL = "https://images.dhan.co/api-data/api-scrip-master.csv"
DHAN_SCRIP_MASTER_CACHE = CACHE_DIR / "api-scrip-master.csv"


def get_dhan_security_mapping() -> dict[str, str]:
    """
    Download Dhan script master and return a mapping of NSE EQ trading symbol
    to security ID. E.g., 'RELIANCE' -> '2885'.
    """
    if not _cache_is_fresh(DHAN_SCRIP_MASTER_CACHE):
        logger.info("Downloading Dhan script master...")
        try:
            resp = httpx.get(DHAN_SCRIP_MASTER_URL, timeout=60)
            resp.raise_for_status()
            # Save raw bytes to avoid encoding issues
            DHAN_SCRIP_MASTER_CACHE.write_bytes(resp.content)
            logger.info("Dhan script master cached.")
        except Exception as exc:
            logger.warning("Failed to download Dhan script master: %s", exc)
            if not DHAN_SCRIP_MASTER_CACHE.exists():
                return {}

    try:
        df = pd.read_csv(DHAN_SCRIP_MASTER_CACHE, low_memory=False)
        nse_eq = df[(df['SEM_EXM_EXCH_ID'] == 'NSE') & (df['SEM_SERIES'] == 'EQ')]
        mapping = {}
        for _, row in nse_eq.iterrows():
            sym = str(row['SEM_TRADING_SYMBOL']).strip()
            sec_id = str(row['SEM_SMST_SECURITY_ID']).strip()
            mapping[sym] = sec_id
        logger.info("Loaded %d NSE EQ symbols from Dhan script master mapping", len(mapping))
        return mapping
    except Exception as exc:
        logger.error("Failed to parse Dhan script master: %s", exc)
        return {}


# ---------------------------------------------------------------------------
# Nifty 500
# ---------------------------------------------------------------------------

NIFTY500_CACHE = CACHE_DIR / "nifty500.json"
SECTORS_CACHE = CACHE_DIR / "sectors.json"

# Wikipedia table URL for Nifty 500 constituent list
NIFTY500_WIKI_URL = (
    "https://en.wikipedia.org/wiki/NIFTY_500"
)

# Reliable CSV source maintained by NSE (direct download)
NIFTY500_NSE_CSV = (
    "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
)


def _update_sector_cache(new_sectors: dict[str, str]) -> None:
    if not new_sectors:
        return
    existing: dict[str, str] = {}
    if SECTORS_CACHE.exists():
        try:
            existing = json.loads(SECTORS_CACHE.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing.update(new_sectors)
    SECTORS_CACHE.write_text(json.dumps(existing), encoding="utf-8")


def get_sector_map() -> dict[str, str]:
    """Return cached ticker -> sector mapping (populated by universe loaders)."""
    if SECTORS_CACHE.exists():
        try:
            return json.loads(SECTORS_CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}
def _cache_is_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    age = time.time() - path.stat().st_mtime
    return age < CACHE_TTL_SECONDS


def get_nifty500_tickers() -> list[str]:
    """
    Return a list of Nifty 500 tickers in yfinance format (e.g. 'RELIANCE.NS').

    Sources tried in order:
      1. Local cache (if < 24 h old)
      2. NSE CSV direct download
      3. Wikipedia HTML table
    """
    if _cache_is_fresh(NIFTY500_CACHE):
        try:
            tickers = json.loads(NIFTY500_CACHE.read_text())
            if len(tickers) > 50:
                logger.info("Nifty 500: loaded %d tickers from cache", len(tickers))
                return tickers
        except Exception as exc:
            logger.warning("Failed to read Nifty 500 cache: %s", exc)

    tickers: list[str] = []

    # --- Try NSE direct CSV ---
    try:
        resp = httpx.get(
            NIFTY500_NSE_CSV,
            headers=_BROWSER_HEADERS,
            timeout=30,
            follow_redirects=True,
        )
        resp.raise_for_status()
        df = pd.read_csv(StringIO(resp.text))
        # Column is typically 'Symbol'
        symbol_col = next(
            (c for c in df.columns if "symbol" in c.lower()), None
        )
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
                _update_sector_cache(sectors)
            logger.info("Nifty 500: fetched %d tickers from NSE CSV", len(tickers))
    except Exception as exc:
        logger.warning("NSE CSV fetch failed: %s", exc)

    # --- Fallback: Wikipedia ---
    if not tickers:
        try:
            resp = httpx.get(
                NIFTY500_WIKI_URL,
                headers=_WIKI_HEADERS,
                timeout=30,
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
                    logger.info(
                        "Nifty 500: fetched %d tickers from Wikipedia", len(tickers)
                    )
                    break
        except Exception as exc:
            logger.warning("Wikipedia fetch failed: %s", exc)

    if tickers:
        NIFTY500_CACHE.write_text(json.dumps(tickers))
        return tickers

    # Last-resort bundled fallback (top 50 Nifty 500 constituents; do not cache as full list)
    fallback = _bundled_nifty50_fallback()
    logger.warning("Using bundled Nifty 50 fallback (%d tickers)", len(fallback))
    return fallback


# ---------------------------------------------------------------------------
# S&P 500 (used as NYSE universe)
# ---------------------------------------------------------------------------

SP500_CACHE = CACHE_DIR / "sp500.json"

SP500_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
SP500_GITHUB_CSV = (
    "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
)


def get_sp500_tickers() -> list[str]:
    """
    Return a list of S&P 500 tickers in plain yfinance format (e.g. 'AAPL').

    Sources tried in order:
      1. Local cache (if < 24 h old and > 50 tickers)
      2. Wikipedia S&P 500 constituent table
      3. GitHub datasets S&P 500 CSV
    """
    if _cache_is_fresh(SP500_CACHE):
        try:
            tickers = json.loads(SP500_CACHE.read_text())
            if len(tickers) > 50:
                logger.info("S&P 500: loaded %d tickers from cache", len(tickers))
                return tickers
        except Exception as exc:
            logger.warning("Failed to read S&P 500 cache: %s", exc)

    tickers: list[str] = []

    try:
        resp = httpx.get(
            SP500_WIKI_URL,
            headers=_WIKI_HEADERS,
            timeout=30,
            follow_redirects=True,
        )
        resp.raise_for_status()
        tables = pd.read_html(StringIO(resp.text), match="Symbol")
        for tbl in tables:
            symbol_col = next(
                (c for c in tbl.columns if "symbol" in str(c).lower()), None
            )
            if symbol_col and len(tbl) > 400:
                raw = tbl[symbol_col].dropna().tolist()
                # BRK.B → BRK-B for yfinance
                tickers = [str(s).strip().replace(".", "-") for s in raw]
                sector_col = next(
                    (c for c in tbl.columns if "sector" in str(c).lower()),
                    None,
                )
                if sector_col:
                    sectors = {
                        str(row[symbol_col]).strip().replace(".", "-"): str(row[sector_col]).strip()
                        for _, row in tbl.iterrows()
                        if pd.notna(row[symbol_col]) and pd.notna(row[sector_col])
                    }
                    _update_sector_cache(sectors)
                logger.info("S&P 500: fetched %d tickers from Wikipedia", len(tickers))
                break
    except Exception as exc:
        logger.warning("S&P 500 Wikipedia fetch failed: %s", exc)

    if not tickers:
        try:
            resp = httpx.get(SP500_GITHUB_CSV, timeout=30, follow_redirects=True)
            resp.raise_for_status()
            df = pd.read_csv(StringIO(resp.text))
            symbol_col = next(
                (c for c in df.columns if "symbol" in str(c).lower()), None
            )
            if symbol_col and len(df) > 400:
                raw = df[symbol_col].dropna().tolist()
                tickers = [str(s).strip().replace(".", "-") for s in raw]
                sector_col = next(
                    (c for c in df.columns if "sector" in str(c).lower()),
                    None,
                )
                if sector_col:
                    sectors = {
                        str(row[symbol_col]).strip().replace(".", "-"): str(row[sector_col]).strip()
                        for _, row in df.iterrows()
                        if pd.notna(row[symbol_col]) and pd.notna(row[sector_col])
                    }
                    _update_sector_cache(sectors)
                logger.info("S&P 500: fetched %d tickers from GitHub CSV", len(tickers))
        except Exception as exc:
            logger.warning("S&P 500 GitHub CSV fetch failed: %s", exc)

    if tickers:
        SP500_CACHE.write_text(json.dumps(tickers))
        return tickers

    fallback = _bundled_sp50_fallback()
    logger.warning("Using bundled SP50 fallback (%d tickers)", len(fallback))
    return fallback


# ---------------------------------------------------------------------------
# Bundled fallbacks (in case network is down)
# ---------------------------------------------------------------------------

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
