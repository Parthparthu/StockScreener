import { useState, useEffect, useRef, useCallback } from 'react';

const DEFAULT_FILTERS = {
  market: 'NSE',
  pe_max: 20.0,
  volume_min: 2.0,
  rsi_min: 50.0,
  sort_by: 'volume_ratio',
  sort_order: 'desc',
};

export function useScreener() {
  const [status, setStatus] = useState('idle'); // idle, scanning, done, error
  const [progress, setProgress] = useState(0);
  const [stats, setStats] = useState({ total_scanned: 0, total_universe: 0 });
  const [results, setResults] = useState([]);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [errorMsg, setErrorMsg] = useState('');
  const [lastUpdated, setLastUpdated] = useState(null);

  const wsRef = useRef(null);
  const filtersRef = useRef(filters);
  const reconnectTimeoutRef = useRef(null);
  const reconnectDelayRef = useRef(1000);
  const intentionalCloseRef = useRef(false);

  filtersRef.current = filters;

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN || wsRef.current?.readyState === WebSocket.CONNECTING) {
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    // When running Vite dev server, we need to point to the backend port (8080)
    // When running in prod, it will be the same host and port
    const host = window.location.port === '5173' ? 'localhost:8080' : window.location.host;
    const wsUrl = `${protocol}//${host}/ws`;

    setStatus('idle');
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      reconnectDelayRef.current = 1000;
      setStatus('scanning');
      setErrorMsg('');

      // Sync current filters (important on reconnect or non-default initial state)
      ws.send(JSON.stringify({ type: 'update_filters', ...filtersRef.current }));
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'ping') return; // heartbeat

        if (msg.status) {
          setStatus(msg.status);
          if (msg.status !== 'error') {
            setErrorMsg('');
          }
        }
        if (msg.progress !== undefined) setProgress(msg.progress);
        if (msg.total_scanned !== undefined || msg.total_universe !== undefined) {
          setStats(prev => ({
            total_scanned: msg.total_scanned ?? prev.total_scanned,
            total_universe: msg.total_universe ?? prev.total_universe,
          }));
        }
        if (msg.results) {
          setResults(msg.results);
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

    ws.onclose = () => {
      console.log('WebSocket disconnected');
      wsRef.current = null;
      if (intentionalCloseRef.current) return;

      setStatus('error');
      setErrorMsg('Connection lost. Reconnecting…');

      // Exponential backoff reconnect
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = setTimeout(() => {
        reconnectDelayRef.current = Math.min(reconnectDelayRef.current * 2, 30000);
        connect();
      }, reconnectDelayRef.current);
    };

    ws.onerror = () => {
      console.error('WebSocket error');
    };
  }, []);

  useEffect(() => {
    intentionalCloseRef.current = false;
    connect();
    return () => {
      intentionalCloseRef.current = true;
      clearTimeout(reconnectTimeoutRef.current);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  const updateFilters = useCallback((newFilters) => {
    const prevFilters = filtersRef.current;
    const updated = { ...prevFilters, ...newFilters };
    const marketChanged = updated.market !== prevFilters.market;

    filtersRef.current = updated;
    setFilters(updated);

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'update_filters', ...updated }));
    }

    if (marketChanged) {
      setStatus('scanning');
      setProgress(0);
      setStats({ total_scanned: 0, total_universe: 0 });
      setResults([]);
    }
  }, []);

  return {
    status,
    progress,
    stats,
    results,
    filters,
    errorMsg,
    lastUpdated,
    updateFilters,
  };
}
