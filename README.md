<div align="center">
  
# 🚀 Real-Time Stock Screener 📈
  
<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python Badge"/>
  <img src="https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi" alt="FastAPI Badge"/>
  <img src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React Badge"/>
  <img src="https://img.shields.io/badge/WebSockets-000000?style=for-the-badge&logo=socket.io&logoColor=white" alt="WebSockets Badge"/>
</p>

### An ultra-fast, real-time stock screener filtering Nifty 500 and NYSE stocks for high-potential trading setups.
  
</div>

---

## ✨ Features

- 🌍 **Multi-Market Support**: Screen stocks from both **Nifty 500 (NSE/India)** and **NYSE (US)**.
- ⚡ **Real-Time Data**: Live-updating dashboard powered by WebSockets.
- 🎯 **Advanced Filtering**:
  - **Value**: Filter by **P/E ratio** (e.g., `< 20`).
  - **Momentum**: Filter by **Volume spike** (e.g., `> 2x` the 20-day average).
  - **Trend**: Filter by **RSI (Relative Strength Index)** (e.g., `> 50`).
- 📊 **Comprehensive Metrics**: Tracks Current Price, P/E Ratio, Volume Ratio, RSI, Day Change %, Market Cap, 52-Week High/Low, and Sector.
- 🎨 **Beautiful UI**: Modern, responsive frontend with built-in **Dark/Light Mode** support.
- 🧠 **Smart Caching & Rate Limiting**: Efficient `yfinance` batch fetching to prevent API throttling.

---

## ⚙️ How It Works

1. **Universe Selection**: The app automatically fetches and caches ticker lists for Nifty 500 and NYSE.
2. **Data Ingestion**: Using `yfinance`, it pulls historical price and volume data in optimized batch requests to respect rate limits.
3. **Indicator Calculation**:
   - Computes a 14-day **RSI** using Wilder's smoothing.
   - Calculates a 20-day **Volume Moving Average** and compares it to today's volume.
   - Extracts valuation metrics like **P/E ratio**.
4. **WebSocket Broadcast**: A background `asyncio` task scans the market every 30 seconds and pushes fresh, filtered results directly to the browser.
5. **Interactive UI**: The frontend dynamically renders the top results, allowing you to tweak thresholds (P/E, Volume, RSI) and sort on-the-fly.

---

## 🛠️ Installation Guide

Follow these steps to get the screener running locally on your machine.

### Prerequisites
- Python **3.13+** installed.
- `git` installed.

### 1. Clone the Repository
```bash
git clone https://github.com/Parthparthu/StockScreener.git
cd StockScreener
```

### 2. Set Up a Virtual Environment (Recommended)
```bash
python -m venv venv
# On Windows
venv\Scripts\activate
# On macOS/Linux
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

---

## 🚀 How to Use Guide

### 1. Start the Server
Run the FastAPI backend from your terminal:
```bash
python main.py
```
*The server will start on port `8080`.*

### 2. Open the Dashboard
Open your favorite web browser and navigate to:
```text
http://localhost:8080
```

### 3. Screen for Stocks
- **Select Market**: Use the dropdown to choose between **NSE (India)** and **NYSE (US)**.
- **Adjust Sliders**: Tweak the **P/E**, **Volume**, and **RSI** thresholds in the sidebar.
- **Sort Data**: Click on any column header to sort the results (e.g., by Highest Volume Ratio or Lowest P/E).
- **Wait for Scan**: The initial scan of 500 stocks may take 1-2 minutes. Progress is shown at the top of the dashboard. Subsequent updates happen automatically every 30 seconds!

---

<div align="center">
  <i>Happy Trading & Investing! 💸</i>
</div>
