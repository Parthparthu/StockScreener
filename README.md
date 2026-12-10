<div align="center">

<!-- Header Hero -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:060913,30:00d4aa,70:6366f1,100:ec4899&height=220&section=header&text=StockScreener%20LIVE&fontSize=54&fontColor=ffffff&fontAlignY=38&desc=Real-Time%20NSE%20Nifty%20500%20%26%20US%20S%26P%20500%20Opportunity%20Scanner&descSize=18&descAlignY=58&animation=fadeIn" width="100%" alt="StockScreener LIVE Banner" />

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.13+"/>
  <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/React-19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React 19"/>
  <img src="https://img.shields.io/badge/Vite-8-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite 8"/>
  <img src="https://img.shields.io/badge/Framer_Motion-12-FF0055?style=for-the-badge&logo=framer&logoColor=white" alt="Framer Motion"/>
  <img src="https://img.shields.io/badge/WebSockets-Live_Stream-00D4AA?style=for-the-badge&logo=socketdotio&logoColor=04120E" alt="WebSockets"/>
  <img src="https://img.shields.io/badge/Data-Yahoo_Finance-720E9E?style=for-the-badge&logo=yahoo&logoColor=white" alt="Yahoo Finance"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/NSE_India-Nifty_500_(₹)-FF9933?style=flat-square" alt="NSE Nifty 500"/>
  <img src="https://img.shields.io/badge/US_Market-S%26P_500_($)-3B82F6?style=flat-square" alt="US S&P 500"/>
  <img src="https://img.shields.io/badge/Default_P%2FE-%E2%89%A4_20-10B981?style=flat-square" alt="P/E Filter"/>
  <img src="https://img.shields.io/badge/Volume_Spike-%E2%89%A5_2.0x-8B5CF6?style=flat-square" alt="Volume Filter"/>
  <img src="https://img.shields.io/badge/RSI_14--Day-%E2%89%A5_50-EC4899?style=flat-square" alt="RSI Filter"/>
  <img src="https://img.shields.io/badge/Auto_Refresh-30s-F59E0B?style=flat-square" alt="Auto Refresh"/>
</p>

<br/>

**A high-speed, WebSocket-powered quantitative stock screener with a modern glassmorphic React dashboard.**  
Continuously scans **500 NSE (India)** or **500 US S&P 500** equities for **value + volume breakout + momentum** setups and streams ranked results live to your browser.

[✨ Features](#-features) • [⚙️ How It Works](#️-how-it-works) • [🛠️ Installation](#️-installation-guide) • [🚀 How to Use](#-how-to-use-guide) • [📡 WebSocket API](#-websocket-protocol) • [📁 Architecture](#-project-structure)

</div>

---

## ✨ Features

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🌍 Dual-Market Coverage</h3>
      <ul>
        <li><b>🇮🇳 NSE India (Nifty 500)</b> — Full 500-stock universe with <code>.NS</code> tickers and <b>₹</b> pricing.</li>
        <li><b>🇺🇸 US Market (S&amp;P 500)</b> — Full 500-company US large-cap universe with <b>$</b> pricing.</li>
        <li><b>Instant Switching</b> — Changing markets cancels any in-flight scan and immediately streams the new universe.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <h3>⚡ Real-Time WebSocket Streaming</h3>
      <ul>
        <li><b>Progressive Batch Updates</b> — Results populate live in batches of <b>50 tickers</b> alongside a real-time progress bar.</li>
        <li><b>30-Second Auto-Rescan</b> — Background <code>asyncio</code> loop automatically refreshes the market every 30s.</li>
        <li><b>Resilient Connection</b> — Built-in 60s heartbeat pings and exponential backoff auto-reconnect (1s → 30s).</li>
      </ul>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🎯 Multi-Factor Screening Engine</h3>
      <ul>
        <li><b>Value (Max P/E Ratio)</b> — Adjustable from <code>1</code> to <code>100</code> (default <code>≤ 20</code>).</li>
        <li><b>Volume Breakout (Min Volume Ratio)</b> — Today's volume vs. 20-day average from <code>1.0×</code> to <code>10.0×</code> (default <code>≥ 2.0×</code>).</li>
        <li><b>Momentum (Min 14-Day RSI)</b> — Wilder's smoothed RSI from <code>1</code> to <code>99</code> (default <code>≥ 50</code>).</li>
        <li><b>Instant Re-Filtering</b> — Adjusting sliders or sort order re-ranks cached scan data instantaneously without waiting for a rescan.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <h3>🎨 Glassmorphic React Dashboard</h3>
      <ul>
        <li><b>Vibrant Dark Glass UI</b> — Ambient teal (<code>#00d4aa</code>) &amp; indigo (<code>#6366f1</code>) glow backdrop with smooth Framer Motion transitions.</li>
        <li><b>Visual Signal Cues</b> — Top-3 gradient rank pills, green highlights for <code>≥ 3.0×</code> volume spikes, color-coded day changes, and RSI overbought/oversold indicators.</li>
        <li><b>6-Column Sorting</b> — Sort ascending or descending by <i>Volume Ratio</i>, <i>RSI</i>, <i>P/E Ratio</i>, <i>Day Change %</i>, <i>Market Cap</i>, or <i>Price</i>.</li>
      </ul>
    </td>
  </tr>
</table>

### 📊 Tracked Stock Metrics

| Column | Badge | Description | Visual Highlighting |
| :--- | :---: | :--- | :--- |
| **Rank** | ![Rank](https://img.shields.io/badge/Top-20-00D4AA?style=flat-square) | Position among top 20 passing equities | Top 3 rendered with teal-indigo gradient badges |
| **Ticker** | ![Ticker](https://img.shields.io/badge/Symbol-NSE%2FUS-6366F1?style=flat-square) | Clean equity symbol (`.NS` stripped in UI) | Bold display typography |
| **Price** | ![Price](https://img.shields.io/badge/Currency-₹%20%2F%20$-10B981?style=flat-square) | Latest adjusted daily close price | Tabular monospace alignment |
| **Change %** | ![Change](https://img.shields.io/badge/Day-%25-3B82F6?style=flat-square) | `(Close − PrevClose) / PrevClose × 100` | **Green** (`> 0%`) / **Red** (`< 0%`) |
| **P/E Ratio** | ![PE](https://img.shields.io/badge/Value-Trailing_PE-F59E0B?style=flat-square) | Trailing Price-to-Earnings ratio | Filtered by `pe_max` |
| **Vol Ratio** | ![Vol](https://img.shields.io/badge/Volume-20D_Avg-8B5CF6?style=flat-square) | `Today Volume ÷ 20-Day Avg Volume` | **Bold Green** on `≥ 3.00×` spikes |
| **RSI (14)** | ![RSI](https://img.shields.io/badge/Momentum-Wilder_14D-EC4899?style=flat-square) | 14-period Wilder's smoothed RSI | **Red** (`≥ 70`) / **Green** (`≤ 30`) |
| **Market Cap** | ![MCap](https://img.shields.io/badge/Cap-M%2FB%2FT-06B6D4?style=flat-square) | Total market capitalization (`M` / `B` / `T`) | Currency-prefixed tabular scale |
| **Sector** | ![Sector](https://img.shields.io/badge/Industry-Tag-64748B?style=flat-square) | Equity sector / industry classification | Styled pill badge |

---

## ⚙️ How It Works

The application combines an **async Python data pipeline** with a **live React WebSocket client**, engineered to scan 500 stocks quickly while avoiding Yahoo Finance rate limits.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#0f172a', 'primaryTextColor': '#f8fafc', 'primaryBorderColor': '#00d4aa', 'lineColor': '#6366f1', 'secondaryColor': '#1e293b', 'tertiaryColor': '#060913'}}}%%
flowchart LR
    A["🌐 Universe Loader<br/>(NSE CSV / Wikipedia / GitHub)"] -->|24h JSON Cache| B["📦 50-Ticker Batches"]
    B --> C["📈 yfinance.download()<br/>35-Day Daily OHLCV"]
    B --> D["💎 Yahoo v7 Batch Quote<br/>curl_cffi + Crumb Auth"]
    C --> E["🧮 Technical Engine<br/>14D Wilder RSI & 20D Vol Ratio"]
    D -->|15m Memory Cache| F["🔍 Filter & Rank Engine<br/>P/E · Vol · RSI → Top 20"]
    E --> F
    F -->|WebSocket /ws<br/>Live Progress + Results| G["⚡ React 19 + Framer Motion<br/>Glassmorphic Dashboard"]

    style A fill:#1e1b4b,stroke:#6366f1,stroke-width:2px,color:#f8fafc
    style B fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#f8fafc
    style C fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#f8fafc
    style D fill:#4c1d95,stroke:#a855f7,stroke-width:2px,color:#f8fafc
    style E fill:#831843,stroke:#ec4899,stroke-width:2px,color:#f8fafc
    style F fill:#78350f,stroke:#f59e0b,stroke-width:2px,color:#f8fafc
    style G fill:#042f2e,stroke:#00d4aa,stroke-width:2px,color:#f8fafc
```

### Under the Hood — Step by Step

1. **Universe Resolution (`screener/universe.py`)**
   - Loads **Nifty 500** tickers from NSE's official CSV (falling back to Wikipedia or a bundled Nifty 50 list) and **S&P 500** tickers from Wikipedia (falling back to GitHub Datasets CSV or a bundled S&P 50 list).
   - Caches ticker lists (`cache/nifty500.json`, `cache/sp500.json`) and sector mappings (`cache/sectors.json`) locally for **24 hours**.
2. **Batch OHLCV History (`screener/fetcher.py`)**
   - Splits the 500-ticker universe into batches of **50 tickers** and calls `yfinance.download(..., period="35d", interval="1d", auto_adjust=True, threads=True)`.
3. **Technical Indicator Math (`screener/rsi.py` & `screener/fetcher.py`)**
   - **14-Day RSI**: Computed using Wilder's exponential smoothing (`ewm(alpha=1/14, adjust=False)`).
   - **20-Day Volume Ratio**: Compares the latest session's volume against the mean volume of the preceding 20 trading sessions.
4. **Rate-Limit-Safe Batch Fundamentals (`screener/fetcher.py`)**
   - Uses a Chrome-impersonated `curl_cffi` session with an HTML-extracted crumb to query Yahoo Finance's `v7/finance/quote` endpoint in **one HTTP request per 50 tickers** for `trailingPE`, `marketCap`, `fiftyTwoWeekHigh`, `fiftyTwoWeekLow`, and `sector`.
   - Caches fundamental data in memory for **15 minutes** (`INFO_CACHE_TTL_S = 900`) so 30-second rescans stay fast and lightweight.
5. **Filtering, Ranking & Streaming (`screener/filters.py` & `main.py`)**
   - Every completed batch is merged into the session's ticker store, filtered against `pe_max`, `volume_min`, and `rsi_min`, sorted, sliced to the **top 20**, and pushed immediately over `/ws`.
   - When all batches finish, a background task waits **30 seconds** and automatically starts the next refresh cycle.

---

## 🛠️ Installation Guide

> [!NOTE]
> **Prerequisites:** Make sure you have **Python 3.13+**, **Node.js 18+** (with `npm`), and **Git** installed on your system.

### 1️⃣ Clone the Repository

```bash
git clone https://github.com/Parthparthu/StockScreener.git
cd StockScreener
```

### 2️⃣ Set Up the Python Backend

Create and activate a virtual environment, then install Python dependencies:

```bash
python -m venv venv
```

<table>
  <tr>
    <th>Windows (PowerShell)</th>
    <th>Windows (CMD)</th>
    <th>macOS / Linux</th>
  </tr>
  <tr>
    <td><code>.\venv\Scripts\Activate.ps1</code></td>
    <td><code>venv\Scripts\activate.bat</code></td>
    <td><code>source venv/bin/activate</code></td>
  </tr>
</table>

```bash
pip install -r requirements.txt
```

### 3️⃣ Build the React Frontend

Install frontend packages and generate the production bundle served by FastAPI:

```bash
cd frontend
npm install
npm run build
cd ..
```

> [!TIP]
> Ensure `frontend/dist/index.html` is generated before launching `main.py` — FastAPI serves this compiled bundle directly at `http://localhost:8080`.

---

## 🚀 How to Use Guide

### Production Mode (Recommended)

Start the FastAPI + Uvicorn server from the project root:

```bash
python main.py
```

Then open your browser to:

```text
http://localhost:8080
```

### Development Mode (Hot Reload Frontend)

If you are customizing the React UI, run the backend and Vite dev server in two separate terminals:

```bash
# Terminal 1 — FastAPI Backend (port 8080)
python main.py

# Terminal 2 — Vite Frontend Dev Server (port 5173, auto-connects to ws://localhost:8080/ws)
cd frontend
npm run dev
```

### Using the Dashboard

1. **Choose a Market** — Click **🇮🇳 NSE India (Nifty 500)** or **🇺🇸 US Market (S&P 500)** in the left sidebar.
2. **Watch Live Progress** — A glowing progress bar tracks scanned tickers (`0 / 500` → `100%`) while qualifying opportunities appear in real time.
3. **Tune Your Screening Criteria** — Drag the sidebar sliders and click **✨ Apply Filters**:
   - **Max P/E Ratio** (`1` – `100`, default `20`)
   - **Min Volume Ratio** (`1.0×` – `10.0×`, default `2.0×`)
   - **Min RSI** (`1` – `99`, default `50`)
4. **Sort Opportunities** — Click any sortable column header (`Price`, `Change`, `P/E`, `Vol Ratio`, `RSI`, `Mkt Cap`) or use the sidebar **Sorting** dropdown & **ASC / DESC** toggle.
5. **Monitor Automatically** — Once a scan completes, the dashboard displays the timestamp and automatically rescans every **30 seconds**.

> [!IMPORTANT]
> If no equities pass strict thresholds (e.g., `Vol Ratio ≥ 5.0×` and `P/E ≤ 10`), the empty state prompts you to relax one or more sliders in the sidebar.

---

## 📡 WebSocket Protocol

The dashboard communicates with FastAPI over `ws://localhost:8080/ws` using JSON frames.

<details>
<summary><b>🔽 Click to expand Server → Client & Client → Server message schemas</b></summary>

#### Server → Client (`scan update`)
```json
{
  "status": "scanning",
  "progress": 0.4,
  "total_scanned": 200,
  "total_universe": 500,
  "market": "NSE",
  "results": [
    {
      "rank": 1,
      "ticker": "RELIANCE.NS",
      "price": 2850.5,
      "day_change_pct": 1.8,
      "pe_ratio": 14.2,
      "volume_ratio": 3.4,
      "rsi": 62.3,
      "market_cap": 1920000000000,
      "week52_high": 3100.0,
      "week52_low": 2100.0,
      "sector": "Energy"
    }
  ]
}
```

#### Client → Server (`update_filters`)
```json
{
  "type": "update_filters",
  "market": "NSE",
  "pe_max": 20.0,
  "volume_min": 2.0,
  "rsi_min": 50.0,
  "sort_by": "volume_ratio",
  "sort_order": "desc"
}
```

</details>

---

## 📁 Project Structure

<details>
<summary><b>📂 Click to expand repository layout</b></summary>

```text
StockScreener/
├── main.py                      # FastAPI entry point, static serving & /ws WebSocket manager
├── requirements.txt             # Python dependencies (FastAPI, Uvicorn, yfinance, pandas, etc.)
├── screener/
│   ├── __init__.py
│   ├── universe.py              # Nifty 500 & S&P 500 loaders + 24h JSON caching & fallbacks
│   ├── fetcher.py               # Batch yfinance OHLCV + curl_cffi v7 quote fundamentals fetcher
│   ├── filters.py               # P/E, Volume Ratio, RSI filtering & top-N ranking
│   └── rsi.py                   # 14-period Wilder's smoothed RSI calculator
├── cache/                       # Auto-generated 24h ticker & sector caches (gitignored)
└── frontend/
    ├── package.json             # React 19, Vite 8, Framer Motion 12, Lucide icons
    ├── index.html
    └── src/
        ├── App.jsx              # Main layout, live scan progress bar & error toast
        ├── hooks/useScreener.js # WebSocket lifecycle, heartbeat & auto-reconnect hook
        └── components/
            ├── TopBar.jsx       # Live status pill & last-updated indicator
            ├── Sidebar.jsx      # Market switcher, filter sliders, sort controls & scan stats
            ├── DataTable.jsx    # Interactive sortable results table with visual badges
            └── Scene.jsx        # Teal & indigo ambient glow backdrop
```

</details>

---

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:060913,30:00d4aa,70:6366f1,100:ec4899&height=110&section=footer" width="100%" alt="Footer Wave" />
  <br/>
  <b>Built with ⚡ FastAPI · React 19 · WebSockets · yfinance</b>
  <br/>
  <sub>Disclaimer: This tool is for informational and educational screening purposes only and does not constitute financial advice.</sub>
</div>
