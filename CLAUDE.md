# CLAUDE.md — Stock Screener Project

## Project Overview
A real-time stock screener web application that:
- Fetches stocks from the **Nifty 500 (NSE/India)** or **NYSE (US)** universe based on user selection
- Filters stocks by: **P/E ratio < 20**, **Volume spike > 2x the 20-day average**, and **RSI > 50**
- Displays a ranked, live-updating dashboard in the browser
- Built with **Python 3.13**, **FastAPI**, **WebSockets**, and a vanilla HTML/CSS/JS frontend

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.13.13 |
| Backend | FastAPI + Uvicorn |
| Real-time | WebSocket (FastAPI native) |
| Data Source | yfinance (Yahoo Finance API) |
| Frontend | Vanilla HTML + CSS + JavaScript |
| Port | **8080** |

---

## Project Structure

```
STOCK2/
├── CLAUDE.md               # This file — project bible
├── requirements.txt        # Python dependencies
├── main.py                 # FastAPI app entry point
├── screener/
│   ├── __init__.py
│   ├── fetcher.py          # yfinance data fetching + caching logic
│   ├── filters.py          # P/E, Volume, RSI filter logic
│   ├── universe.py         # Nifty 500 / NYSE ticker universe loader
│   └── rsi.py              # RSI calculation utility
├── cache/
│   └── .gitkeep            # Cached ticker lists (JSON, refreshed daily)
└── static/
    ├── index.html          # Main UI
    ├── style.css           # Dark/Light theme styles
    └── app.js              # WebSocket client + UI logic
```

---

## Configuration Defaults

| Parameter | Default | Adjustable in UI |
|---|---|---|
| Market | Nifty 500 (NSE) | Yes (dropdown) |
| P/E Threshold | < 20 | Yes (slider, range 1–100) |
| Volume Ratio Threshold | > 2.0x | Yes (slider, range 1.0–10.0) |
| RSI Threshold | > 50 | Yes (slider, range 1–100) |
| Top N Results | 20 | Fixed |
| Sort Column | Volume Ratio | User-selectable (any column) |
| Refresh Interval | 30 seconds | Fixed |

---

## Data Fetched Per Stock

| Column | Source |
|---|---|
| Ticker | Universe list |
| Current Price | `yfinance` fast_info / history |
| P/E Ratio | `yfinance` info.trailingPE |
| Volume Ratio | Today volume / 20-day avg volume |
| RSI (14-day) | Computed from 30-day price history |
| Day Change % | (Close - PrevClose) / PrevClose * 100 |
| Market Cap | `yfinance` info.marketCap |
| 52-Week High | `yfinance` info.fiftyTwoWeekHigh |
| 52-Week Low | `yfinance` info.fiftyTwoWeekLow |
| Sector | `yfinance` info.sector |

---

## Rate Limiting Strategy

- yfinance does not have an official public rate limit, but Yahoo Finance infrastructure
  throttles aggressively at ~2,000 requests/hour per IP.
- **Mitigation**:
  - Use `yfinance.download()` in batch mode for price history (1 call = many tickers)
  - Use `yfinance.Tickers()` for batch info fetching
  - Add a small delay between individual ticker `.info` calls (~0.2s)
  - Cache the ticker universe locally (JSON file, refreshed every 24 hours)
  - Cache RSI/volume calculations for the current scan cycle

---

## WebSocket Protocol

**Server → Client (every 30s):**
```json
{
  "status": "scanning" | "done" | "error",
  "progress": 0.0–1.0,
  "total_scanned": 120,
  "total_universe": 500,
  "results": [
    {
      "ticker": "RELIANCE.NS",
      "price": 2850.5,
      "pe_ratio": 14.2,
      "volume_ratio": 3.4,
      "rsi": 62.3,
      "day_change_pct": 1.8,
      "market_cap": 1920000000000,
      "week52_high": 3100.0,
      "week52_low": 2100.0,
      "sector": "Energy"
    }
  ]
}
```

**Client → Server (filter update):**
```json
{
  "type": "update_filters",
  "market": "NSE" | "NYSE",
  "pe_max": 20,
  "volume_min": 2.0,
  "rsi_min": 50,
  "sort_by": "volume_ratio" | "rsi" | "pe_ratio" | "day_change_pct",
  "sort_order": "desc" | "asc"
}
```

---

## Running the App

```bash
pip install -r requirements.txt
python main.py
# Open browser at http://localhost:8080
```

---

## Key Notes for Claude

1. **NSE tickers** use the `.NS` suffix in yfinance (e.g., `RELIANCE.NS`)
2. **NYSE tickers** use plain symbols (e.g., `AAPL`)
3. Nifty 500 list is scraped from NSE India or loaded from a curated CSV; cached as `cache/nifty500.json`
4. NYSE list is fetched from a public source (e.g., datahub.io or ftp.nasdaqtrader.com); cached as `cache/nyse.json`
5. RSI is calculated using a 14-period Wilder's smoothing on 30-day daily close data
6. Volume ratio = today's volume / mean(last 20 days' volume)
7. The screener runs in a background `asyncio` task; results are pushed via WebSocket
8. The frontend handles both dark and light themes via a CSS class toggle on `<body>`
9. Progress bar shown during scan since 500 stocks take ~1–2 minutes for first scan
10. Error handling: if a ticker fails to fetch, it is silently skipped and logged
