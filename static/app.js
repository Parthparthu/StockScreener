/**
 * app.js — Stock Screener WebSocket Client
 *
 * Responsibilities:
 *  - Opens and maintains a WebSocket connection to the FastAPI backend
 *  - Sends filter/sort update messages when the user changes controls
 *  - Receives scan progress + result updates and renders them in the table
 *  - Handles dark/light theme toggle
 *  - Shows toast notifications for key events
 *  - Auto-reconnects on disconnect with exponential back-off
 */

(() => {
  'use strict';

  // ── DOM refs ──────────────────────────────────────────────────────────────
  const $body           = document.body;
  const $themeToggle    = document.getElementById('theme-toggle');
  const $themeIcon      = $themeToggle.querySelector('.theme-icon');
  const $statusDot      = document.getElementById('status-indicator');
  const $statusText     = document.getElementById('status-text');
  const $lastUpdated    = document.getElementById('last-updated');

  const $btnNSE         = document.getElementById('btn-nse');
  const $btnNYSE        = document.getElementById('btn-nyse');

  const $peSlider       = document.getElementById('pe-slider');
  const $peValue        = document.getElementById('pe-value');
  const $volSlider      = document.getElementById('vol-slider');
  const $volValue       = document.getElementById('vol-value');
  const $rsiSlider      = document.getElementById('rsi-slider');
  const $rsiValue       = document.getElementById('rsi-value');
  const $applyBtn       = document.getElementById('apply-filters');

  const $sortSelect     = document.getElementById('sort-select');
  const $sortOrderBtn   = document.getElementById('sort-order-btn');

  const $progressContainer = document.getElementById('progress-container');
  const $progressBar    = document.getElementById('progress-bar');
  const $progressLabel  = document.getElementById('progress-label');
  const $progressPct    = document.getElementById('progress-pct');

  const $marketLabel    = document.getElementById('market-label-display');
  const $resultsCount   = document.getElementById('results-count');
  const $resultsBody    = document.getElementById('results-body');
  const $emptyState     = document.getElementById('empty-state');
  const $skeletonWrap   = document.getElementById('skeleton-wrapper');
  const $toast          = document.getElementById('toast');

  const $statUniverse   = document.getElementById('stat-universe');
  const $statScanned    = document.getElementById('stat-scanned');
  const $statPassed     = document.getElementById('stat-passed');
  const $statShown      = document.getElementById('stat-shown');

  // ── State ─────────────────────────────────────────────────────────────────
  let ws                  = null;
  let reconnectDelay      = 1000;
  let reconnectTimer      = null;
  let firstResultReceived = false;
  let toastTimer          = null;

  const state = {
    market:     'NSE',
    pe_max:     20,
    volume_min: 2.0,
    rsi_min:    50,
    sort_by:    'volume_ratio',
    sort_order: 'desc',
  };

  // ── Theme ─────────────────────────────────────────────────────────────────
  const savedTheme = localStorage.getItem('theme') || 'dark';
  applyTheme(savedTheme);

  function applyTheme(theme) {
    $body.setAttribute('data-theme', theme);
    document.documentElement.setAttribute('data-theme', theme);
    $themeIcon.textContent = theme === 'dark' ? '☀️' : '🌙';
    localStorage.setItem('theme', theme);
  }

  $themeToggle.addEventListener('click', () => {
    const current = $body.getAttribute('data-theme');
    applyTheme(current === 'dark' ? 'light' : 'dark');
  });

  // ── Slider live updates ───────────────────────────────────────────────────
  $peSlider.addEventListener('input', () => {
    $peValue.textContent = $peSlider.value;
  });
  $volSlider.addEventListener('input', () => {
    $volValue.textContent = parseFloat($volSlider.value).toFixed(1) + '×';
  });
  $rsiSlider.addEventListener('input', () => {
    $rsiValue.textContent = $rsiSlider.value;
  });

  // ── Market buttons ────────────────────────────────────────────────────────
  [$btnNSE, $btnNYSE].forEach(btn => {
    btn.addEventListener('click', () => {
      const mkt = btn.dataset.market;
      if (state.market === mkt) return;
      state.market = mkt;
      $btnNSE.classList.toggle('active', mkt === 'NSE');
      $btnNYSE.classList.toggle('active', mkt === 'NYSE');
      $btnNSE.setAttribute('aria-pressed', mkt === 'NSE');
      $btnNYSE.setAttribute('aria-pressed', mkt === 'NYSE');
      $marketLabel.textContent = mkt === 'NSE' ? 'Nifty 500' : 'S&P 500';
      sendFilters();
      showToast(`Switched to ${mkt === 'NSE' ? '🇮🇳 Nifty 500' : '🇺🇸 S&P 500'} — starting new scan`);
      resetTable();
    });
  });

  // ── Sort order toggle ─────────────────────────────────────────────────────
  $sortOrderBtn.addEventListener('click', () => {
    const newOrder = state.sort_order === 'desc' ? 'asc' : 'desc';
    state.sort_order = newOrder;
    $sortOrderBtn.dataset.order = newOrder;
    $sortOrderBtn.querySelector('.sort-icon').textContent = newOrder === 'desc' ? '↓' : '↑';
    $sortOrderBtn.querySelector('.sort-label').textContent = newOrder.toUpperCase();
    sendFilters();
  });

  $sortSelect.addEventListener('change', () => {
    state.sort_by = $sortSelect.value;
    sendFilters();
  });

  // ── Apply filters button ──────────────────────────────────────────────────
  $applyBtn.addEventListener('click', () => {
    state.pe_max     = parseFloat($peSlider.value);
    state.volume_min = parseFloat($volSlider.value);
    state.rsi_min    = parseFloat($rsiSlider.value);
    sendFilters();
    showToast('Filters applied — restarting scan');
  });

  // ── WebSocket ─────────────────────────────────────────────────────────────
  function connect() {
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
    const url = `${protocol}://${location.host}/ws`;

    ws = new WebSocket(url);
    setStatus('idle', 'Connecting…');

    ws.addEventListener('open', () => {
      reconnectDelay = 1000;
      setStatus('scanning', 'Connected — scan starting…');
      showToast('✅ Connected to server');
    });

    ws.addEventListener('message', (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      if (msg.type === 'ping') return; // heartbeat
      handleMessage(msg);
    });

    ws.addEventListener('close', () => {
      setStatus('error', 'Disconnected');
      scheduleReconnect();
    });

    ws.addEventListener('error', () => {
      setStatus('error', 'Connection error');
    });
  }

  function scheduleReconnect() {
    if (reconnectTimer) clearTimeout(reconnectTimer);
    reconnectTimer = setTimeout(() => {
      setStatus('idle', `Reconnecting…`);
      connect();
      reconnectDelay = Math.min(reconnectDelay * 2, 30000);
    }, reconnectDelay);
  }

  function sendFilters() {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const msg = {
      type:       'update_filters',
      market:     state.market,
      pe_max:     state.pe_max,
      volume_min: state.volume_min,
      rsi_min:    state.rsi_min,
      sort_by:    state.sort_by,
      sort_order: state.sort_order,
    };
    ws.send(JSON.stringify(msg));
  }

  // ── Message handler ───────────────────────────────────────────────────────
  function handleMessage(msg) {
    const { status, progress, total_scanned, total_universe, results, market } = msg;

    // Update stats
    if (total_universe != null) $statUniverse.textContent = fmt(total_universe);
    if (total_scanned  != null) $statScanned.textContent  = fmt(total_scanned);
    if (results != null) {
      $statPassed.textContent = fmt(results.length);
      $statShown.textContent  = fmt(Math.min(results.length, 20));
    }

    // Status indicator
    if (status === 'scanning') {
      setStatus('scanning', `Scanning… (${Math.round((progress || 0) * 100)}%)`);
    } else if (status === 'done') {
      setStatus('done', 'Scan complete');
      $lastUpdated.textContent = `Updated ${formatTime(new Date())}`;
    } else if (status === 'error') {
      setStatus('error', 'Scan error — check screener.log');
      showToast('⚠️ ' + (msg.message || 'Scan error'));
    }

    // Progress bar
    const pct = Math.round((progress || 0) * 100);
    $progressBar.style.width = pct + '%';
    $progressBar.setAttribute('aria-valuenow', pct);
    $progressPct.textContent = pct + '%';

    if (status === 'scanning' && total_scanned > 0) {
      $progressLabel.textContent = `Scanning ${fmt(total_scanned)} / ${fmt(total_universe || 0)} tickers…`;
    } else if (status === 'done') {
      $progressLabel.textContent = `Scan complete — ${fmt(total_scanned || 0)} tickers processed`;
      setTimeout(() => $progressContainer.classList.add('hidden'), 2000);
    }

    if (status === 'scanning') {
      $progressContainer.classList.remove('hidden');
    }

    // Render results
    if (results != null) {
      renderTable(results);
    }
  }

  // ── Table rendering ───────────────────────────────────────────────────────
  function renderTable(results) {
    if (!firstResultReceived && results.length > 0) {
      firstResultReceived = true;
      $skeletonWrap.hidden = true;
    }

    if (results.length === 0) {
      $resultsBody.innerHTML = '';
      $emptyState.hidden = false;
      $resultsCount.textContent = '0 results';
      return;
    }

    $emptyState.hidden = true;
    $resultsCount.textContent = `${results.length} result${results.length !== 1 ? 's' : ''}`;

    const fragment = document.createDocumentFragment();
    results.forEach((stock, idx) => {
      const tr = buildRow(stock, idx);
      fragment.appendChild(tr);
    });

    $resultsBody.innerHTML = '';
    $resultsBody.appendChild(fragment);
  }

  function buildRow(stock, idx) {
    const tr = document.createElement('tr');
    tr.style.animationDelay = `${idx * 30}ms`;

    const rank = stock.rank || (idx + 1);
    const market = state.market;
    const currency = market === 'NSE' ? '₹' : '$';

    // Rank
    const rankClass = rank === 1 ? 'rank-1' : rank === 2 ? 'rank-2' : rank === 3 ? 'rank-3' : 'rank-other';
    const rankCell = `<td class="col-rank"><span class="rank-badge ${rankClass}">${rank}</span></td>`;

    // Ticker
    const ticker = stock.ticker || '—';
    const displayTicker = market === 'NSE' ? ticker.replace('.NS', '') : ticker;
    const tickerCell = `<td class="col-ticker"><span class="ticker-chip">${esc(displayTicker)}</span></td>`;

    // Price
    const price = stock.price != null ? `${currency}${fmtNum(stock.price, 2)}` : '—';
    const priceCell = `<td class="col-price">${price}</td>`;

    // Day change
    const chg = stock.day_change_pct;
    let chgClass = 'neutral', chgText = '—';
    if (chg != null) {
      chgClass = chg > 0 ? 'positive' : chg < 0 ? 'negative' : 'neutral';
      chgText = (chg > 0 ? '+' : '') + fmtNum(chg, 2) + '%';
    }
    const changeCell = `<td class="col-change ${chgClass}">${chgText}</td>`;

    // P/E
    const pe = stock.pe_ratio;
    let peClass = 'pe-medium', peText = '—';
    if (pe != null) {
      peText = fmtNum(pe, 1);
      peClass = pe < 10 ? 'pe-low' : pe < 20 ? 'pe-medium' : 'pe-high';
    }
    const peCell = `<td class="col-pe"><span class="pe-chip ${peClass}">${peText}</span></td>`;

    // Volume ratio
    const vol = stock.volume_ratio;
    let volClass = 'vol-normal', volText = '—';
    if (vol != null) {
      volText = fmtNum(vol, 2) + '×';
      volClass = vol >= 5 ? 'vol-high' : vol >= 2 ? 'vol-medium' : 'vol-normal';
    }
    const volCell = `<td class="col-vol"><span class="vol-badge ${volClass}">${volText}</span></td>`;

    // RSI
    const rsi = stock.rsi;
    let rsiClass = 'rsi-neutral', rsiText = '—';
    if (rsi != null) {
      rsiText = fmtNum(rsi, 1);
      rsiClass = rsi >= 70 ? 'rsi-hot' : rsi >= 60 ? 'rsi-strong' : rsi >= 50 ? 'rsi-moderate' : 'rsi-neutral';
    }
    const rsiCell = `<td class="col-rsi"><span class="rsi-badge ${rsiClass}">${rsiText}</span></td>`;

    // Market cap
    const mcap = stock.market_cap;
    const mcapCell = `<td class="col-mktcap">${mcap != null ? fmtMarketCap(mcap, currency) : '—'}</td>`;

    // 52W High / Low
    const h52 = stock.week52_high;
    const l52 = stock.week52_low;
    const h52Cell = `<td class="col-52h">${h52 != null ? `${currency}${fmtNum(h52, 2)}` : '—'}</td>`;
    const l52Cell = `<td class="col-52l">${l52 != null ? `${currency}${fmtNum(l52, 2)}` : '—'}</td>`;

    // Sector
    const sector = stock.sector || 'N/A';
    const sectorCell = `<td class="col-sector"><span class="sector-pill" title="${esc(sector)}">${esc(sector)}</span></td>`;

    tr.innerHTML = rankCell + tickerCell + priceCell + changeCell + peCell + volCell + rsiCell + mcapCell + h52Cell + l52Cell + sectorCell;
    return tr;
  }

  // ── Helpers ───────────────────────────────────────────────────────────────
  function setStatus(type, text) {
    $statusDot.className = `status-dot ${type}`;
    $statusText.textContent = text;
  }

  function resetTable() {
    firstResultReceived = false;
    $resultsBody.innerHTML = '';
    $emptyState.hidden = true;
    $skeletonWrap.hidden = false;
    $progressBar.style.width = '0%';
    $progressPct.textContent = '0%';
    $progressLabel.textContent = 'Starting scan…';
    $progressContainer.classList.remove('hidden');
    $statUniverse.textContent = '—';
    $statScanned.textContent  = '—';
    $statPassed.textContent   = '—';
    $statShown.textContent    = '—';
    $resultsCount.textContent = '0 results';
  }

  function showToast(msg) {
    $toast.textContent = msg;
    $toast.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $toast.classList.remove('show'), 3500);
  }

  function fmt(n) {
    if (n == null) return '—';
    return Number(n).toLocaleString();
  }

  function fmtNum(n, decimals = 2) {
    if (n == null) return '—';
    return Number(n).toLocaleString(undefined, {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function fmtMarketCap(n, currency) {
    if (n == null) return '—';
    if (n >= 1e12) return currency + (n / 1e12).toFixed(2) + 'T';
    if (n >= 1e9)  return currency + (n / 1e9).toFixed(2) + 'B';
    if (n >= 1e6)  return currency + (n / 1e6).toFixed(2) + 'M';
    return currency + fmt(n);
  }

  function formatTime(d) {
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  }

  function esc(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // ── Boot ──────────────────────────────────────────────────────────────────
  connect();

})();
