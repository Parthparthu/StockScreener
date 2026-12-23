import { useState, useEffect, useRef, useCallback } from 'react';
import { applyFilters, rankStocks } from '../utils/screenerFilters';

const DEFAULT_FILTERS = {
  market: 'NSE',
  pe_max: 20.0,
  volume_min: 2.0,
  rsi_min: 50.0,
  sort_by: 'volume_ratio',
  sort_order: 'desc',
};

const BACKEND_STORAGE_KEY = 'stockscreener_backend_url';
const SNAPSHOT_POLL_INTERVAL_MS = 60_000;

export function normalizeWsUrl(raw) {
  const trimmed = String(raw || '').trim();
  if (!trimmed) return null;
  if (/^(javascript|data|vbscript|file):/i.test(trimmed)) return null;

  let candidate = trimmed;
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(candidate)) {
    if (!/^(wss?|https?):\/\//i.test(candidate)) return null;
  } else {
    candidate = `wss://${candidate}`;
  }

  let normalized = candidate
    .replace(/^https:\/\//i, 'wss://')
    .replace(/^http:\/\//i, 'ws://')
    .replace(/\/+$/, '');

  if (!normalized.endsWith('/ws')) {
    normalized = `${normalized}/ws`;
  }

  try {
    const parsed = new URL(normalized);
    if ((parsed.protocol !== 'ws:' && parsed.protocol !== 'wss:') || !parsed.hostname) {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}

function getStoredBackendUrl() {
  if (typeof window === 'undefined') return '';
  try {
    return window.localStorage.getItem(BACKEND_STORAGE_KEY) || '';
  } catch {
    return '';
  }
}

function resolveExplicitWsUrl() {
  if (typeof window === 'undefined') return null;
  const params = new URLSearchParams(window.location.search);
  const raw = params.get('backend') || getStoredBackendUrl() || import.meta.env.VITE_WS_URL || '';
  return normalizeWsUrl(raw);
}

function isStaticHosting() {
  if (typeof window === 'undefined') return false;
  if (import.meta.env.VITE_STATIC_ONLY === 'true') return true;
  return window.location.hostname.endsWith('.github.io');
}

export function useScreener() {
  const [mode, setMode] = useState('live'); // 'live' | 'snapshot'
  const [connectionState, setConnectionState] = useState('connecting'); // connecting, connected, disconnected, snapshot
  const [status, setStatus] = useState('idle'); // idle, scanning, done, error
  const [progress, setProgress] = useState(0);
  const [stats, setStats] = useState({ total_scanned: 0, total_universe: 0 });
  const [results, setResults] = useState([]);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [errorMsg, setErrorMsg] = useState('');
  const [lastUpdated, setLastUpdated] = useState(null);
  const [backendUrl, setBackendUrlState] = useState(() => resolveExplicitWsUrl() || '');
  const [isSyncingFeed, setIsSyncingFeed] = useState(false);
  const [dataHealth, setDataHealth] = useState({
    coverage: '',
    freshness: 'historical',
    universeDegraded: false,
    provider: 'yahoo_finance_unofficial',
  });

  const wsRef = useRef(null);
  const modeRef = useRef('live');
  const filtersRef = useRef(filters);
  const reconnectTimeoutRef = useRef(null);
  const reconnectDelayRef = useRef(1000);
  const intentionalCloseRef = useRef(false);
  const hasConnectedOnceRef = useRef(false);
  const snapshotCacheRef = useRef({});
  const fetchAbortRef = useRef(null);
  const lastMetaCheckRef = useRef(0);

  filtersRef.current = filters;

  const computeSnapshotResults = useCallback((rawStocks, activeFilters) => {
    const filtered = applyFilters(rawStocks, activeFilters);
    return rankStocks(filtered, activeFilters);
  }, []);

  const loadSnapshot = useCallback(
    async (market, { force = false, silent = false } = {}) => {
      const cacheKey = market.toUpperCase();
      const cached = snapshotCacheRef.current[cacheKey];

      if (cached && !force) {
        const ranked = computeSnapshotResults(cached.stocks, filtersRef.current);
        setMode('snapshot');
        modeRef.current = 'snapshot';
        setConnectionState('snapshot');
        setStatus('done');
        setProgress(1);
        setStats({
          total_scanned: cached.total_scanned ?? cached.stocks.length,
          total_universe: cached.total_universe ?? cached.stocks.length,
        });
        setResults(ranked);
        setLastUpdated(cached.generated_at ? new Date(cached.generated_at) : null);
        setDataHealth({
          coverage:
            cached.coverage_summary ||
            `${cached.successfully_validated ?? cached.stocks.length} / ${cached.total_universe ?? cached.stocks.length} symbols validated`,
          freshness: cached.freshness_status || 'historical',
          universeDegraded: Boolean(cached.universe_degraded),
          provider: cached.provider || 'yahoo_finance_unofficial',
        });
        setErrorMsg('');
        return true;
      }

      if (fetchAbortRef.current) {
        fetchAbortRef.current.abort();
      }
      const controller = new AbortController();
      fetchAbortRef.current = controller;

      if (!silent) {
        setStatus('scanning');
        setProgress(0.35);
      }
      setIsSyncingFeed(true);
      setErrorMsg('');

      try {
        const fileName = cacheKey === 'NSE' ? 'nse.json' : 'nyse.json';
        const url = `./data/${fileName}?t=${Date.now()}`;
        const resp = await fetch(url, {
          cache: 'no-store',
          signal: controller.signal,
        });
        if (!resp.ok) {
          throw new Error(`Snapshot HTTP ${resp.status}`);
        }
        const payload = await resp.json();
        if (!Array.isArray(payload?.stocks)) {
          throw new Error('Invalid snapshot payload');
        }

        snapshotCacheRef.current[cacheKey] = payload;
        const ranked = computeSnapshotResults(payload.stocks, filtersRef.current);

        setMode('snapshot');
        modeRef.current = 'snapshot';
        setConnectionState('snapshot');
        setStatus('done');
        setProgress(1);
        setStats({
          total_scanned: payload.total_scanned ?? payload.stocks.length,
          total_universe: payload.total_universe ?? payload.stocks.length,
        });
        setResults(ranked);
        setLastUpdated(payload.generated_at ? new Date(payload.generated_at) : new Date());
        setDataHealth({
          coverage:
            payload.coverage_summary ||
            `${payload.successfully_validated ?? payload.stocks.length} / ${payload.total_universe ?? payload.stocks.length} symbols validated`,
          freshness: payload.freshness_status || 'historical',
          universeDegraded: Boolean(payload.universe_degraded),
          provider: payload.provider || 'yahoo_finance_unofficial',
        });
        setErrorMsg('');
        return true;
      } catch (err) {
        if (err?.name === 'AbortError') {
          return false;
        }
        console.error('Failed to load snapshot:', err);
        if (!silent) {
          setConnectionState('disconnected');
      setStatus('error');
          setErrorMsg('Failed to load market snapshot. Please try refreshing.');
        }
        return false;
      } finally {
        setIsSyncingFeed(false);
      }
    },
    [computeSnapshotResults],
  );

  const checkForSnapshotUpdate = useCallback(
    async ({ forceFetch = false } = {}) => {
      if (modeRef.current !== 'snapshot') return;
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;

      const now = Date.now();
      if (!forceFetch && now - lastMetaCheckRef.current < 15_000) return;
      lastMetaCheckRef.current = now;

      const marketKey = filtersRef.current.market.toUpperCase();
      const currentGeneratedAt = snapshotCacheRef.current[marketKey]?.generated_at;

      try {
        const resp = await fetch(`./data/meta.json?t=${now}`, { cache: 'no-store' });
        if (!resp.ok) return;
        const meta = await resp.json();
        const remoteGeneratedAt = meta?.[marketKey]?.generated_at;

        if (!remoteGeneratedAt) return;
        if (!currentGeneratedAt || remoteGeneratedAt !== currentGeneratedAt) {
          await loadSnapshot(marketKey, { force: true, silent: Boolean(currentGeneratedAt) });
        }
      } catch {
        // Silent background poll failure; keep existing snapshot intact
      }
    },
    [loadSnapshot],
  );

  const connect = useCallback(() => {
    const explicitUrl = resolveExplicitWsUrl();
    setBackendUrlState(explicitUrl || '');

    // When hosted on GitHub Pages without an explicit backend URL, use auto-polling GitHub snapshots
    if (!explicitUrl && isStaticHosting()) {
      modeRef.current = 'snapshot';
      setMode('snapshot');
      setConnectionState('snapshot');
      loadSnapshot(filtersRef.current.market);
      return;
    }

    if (
      wsRef.current?.readyState === WebSocket.OPEN ||
      wsRef.current?.readyState === WebSocket.CONNECTING
    ) {
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.port === '5173' ? 'localhost:8080' : window.location.host;
    const wsUrl = explicitUrl || `${protocol}//${host}/ws`;

    setConnectionState('connecting');
    setStatus('idle');
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      hasConnectedOnceRef.current = true;
      reconnectDelayRef.current = 1000;
      modeRef.current = 'live';
      setMode('live');
      setConnectionState('connected');
      setStatus('scanning');
      setErrorMsg('');

      ws.send(JSON.stringify({ type: 'update_filters', ...filtersRef.current }));
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'ping') return;

        if (msg.status) {
          setStatus(msg.status);
          if (msg.status !== 'error') {
            setErrorMsg('');
          }
        }
        if (msg.progress !== undefined) setProgress(msg.progress);
        if (msg.total_scanned !== undefined || msg.total_universe !== undefined) {
          setStats((prev) => ({
            total_scanned: msg.total_scanned ?? prev.total_scanned,
            total_universe: msg.total_universe ?? prev.total_universe,
          }));
        }
        if (msg.results) {
          setResults(msg.results);
        }
        if (msg.coverage || msg.freshness || msg.provider) {
          setDataHealth((prev) => ({
            coverage: msg.coverage ?? prev.coverage,
            freshness: msg.freshness ?? prev.freshness,
            universeDegraded: msg.universe_degraded ?? prev.universeDegraded,
            provider: msg.provider ?? prev.provider,
          }));
        }
        if (msg.status === 'done') {
          setLastUpdated(new Date());
        }
        if (msg.status === 'error' && msg.message) {
          setErrorMsg(msg.message);
        }
      } catch (err) {
        console.error('Failed to parse WS message', err);
      }
    };

    ws.onclose = async () => {
      console.log('WebSocket disconnected');
      wsRef.current = null;
      if (intentionalCloseRef.current) return;

      // If WebSocket never connected (e.g. static hosting), fall back to snapshot mode unless explicit backend was requested
      if (!hasConnectedOnceRef.current && !explicitUrl) {
        const loaded = await loadSnapshot(filtersRef.current.market);
        if (loaded) {
          return;
        }
      }

      setConnectionState('disconnected');
      setStatus('error');
      setErrorMsg(
        explicitUrl
          ? 'Could not reach live backend. Retrying…'
          : 'Connection lost. Reconnecting…',
      );

      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = setTimeout(() => {
        reconnectDelayRef.current = Math.min(reconnectDelayRef.current * 2, 30000);
        connect();
      }, reconnectDelayRef.current);
    };

    ws.onerror = () => {
      console.error('WebSocket error');
    };
  }, [loadSnapshot]);

  useEffect(() => {
    intentionalCloseRef.current = false;
    connect();
    return () => {
      intentionalCloseRef.current = true;
      clearTimeout(reconnectTimeoutRef.current);
      if (fetchAbortRef.current) {
        fetchAbortRef.current.abort();
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  // Auto-poll meta.json every 60s in snapshot mode & check immediately when returning to tab
  useEffect(() => {
    if (mode !== 'snapshot') return undefined;

    const intervalId = window.setInterval(() => {
      checkForSnapshotUpdate();
    }, SNAPSHOT_POLL_INTERVAL_MS);

    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        checkForSnapshotUpdate();
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [mode, checkForSnapshotUpdate]);

  const updateFilters = useCallback(
    (newFilters) => {
      const prevFilters = filtersRef.current;
      const updated = { ...prevFilters, ...newFilters };
      const marketChanged = updated.market !== prevFilters.market;

      filtersRef.current = updated;
      setFilters(updated);

      if (modeRef.current === 'snapshot') {
        const cacheKey = updated.market.toUpperCase();
        const cached = snapshotCacheRef.current[cacheKey];
        if (marketChanged || !cached) {
          if (marketChanged) {
            setResults([]);
            setStats({ total_scanned: 0, total_universe: 0 });
          }
          loadSnapshot(updated.market);
        } else {
          setResults(computeSnapshotResults(cached.stocks, updated));
        }
        return;
      }

      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'update_filters', ...updated }));
      }

      if (marketChanged) {
        setStatus('scanning');
        setProgress(0);
        setStats({ total_scanned: 0, total_universe: 0 });
        setResults([]);
      }
    },
    [computeSnapshotResults, loadSnapshot],
  );

  const refreshSnapshot = useCallback(() => {
    if (modeRef.current === 'snapshot') {
      loadSnapshot(filtersRef.current.market, { force: true });
    }
  }, [loadSnapshot]);

  const configureBackend = useCallback(
    (rawUrl) => {
      const normalized = rawUrl ? normalizeWsUrl(rawUrl) : '';
      if (rawUrl && !normalized) {
        return { ok: false, error: 'Enter a valid ws:// or wss:// URL.' };
      }

      try {
        if (normalized) {
          window.localStorage.setItem(BACKEND_STORAGE_KEY, normalized);
        } else {
          window.localStorage.removeItem(BACKEND_STORAGE_KEY);
        }
      } catch {
        // Ignore storage errors
      }

      // Remove ?backend= query param if clearing so it does not re-override
      if (!normalized && typeof window !== 'undefined') {
        const url = new URL(window.location.href);
        if (url.searchParams.has('backend')) {
          url.searchParams.delete('backend');
          window.history.replaceState({}, '', url.toString());
        }
      }

      clearTimeout(reconnectTimeoutRef.current);
      if (wsRef.current) {
        intentionalCloseRef.current = true;
        wsRef.current.close();
        wsRef.current = null;
      }
      intentionalCloseRef.current = false;
      hasConnectedOnceRef.current = false;
      reconnectDelayRef.current = 1000;
      setResults([]);
      setStats({ total_scanned: 0, total_universe: 0 });
      connect();
      return { ok: true };
    },
    [connect],
  );

  return {
    mode,
    connectionState,
    status,
    progress,
    stats,
    results,
    filters,
    errorMsg,
    lastUpdated,
    backendUrl,
    isSyncingFeed,
    dataHealth,
    updateFilters,
    refreshSnapshot,
    configureBackend,
  };
}
