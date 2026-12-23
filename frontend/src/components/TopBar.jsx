import { useState, useEffect, useRef } from 'react';
import { Zap, RefreshCw, Radio, X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

function formatRelativeAge(date) {
  if (!date) return null;
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 45) return 'just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function TopBar({
  status,
  connectionState = 'connected',
  lastUpdated,
  mode = 'live',
  backendUrl = '',
  isSyncingFeed = false,
  dataHealth = null,
  onRefresh,
  onConfigureBackend,
}) {
  const isScanning = status === 'scanning';
  const isScanError = status === 'error';
  const isSnapshot = mode === 'snapshot' || connectionState === 'snapshot';
  const isDisconnected = !isSnapshot && connectionState === 'disconnected';
  const isConnecting = !isSnapshot && connectionState === 'connecting';

  const [, setTick] = useState(0);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [draftUrl, setDraftUrl] = useState(backendUrl);
  const [formError, setFormError] = useState('');

  const triggerBtnRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    setDraftUrl(backendUrl);
  }, [backendUrl]);

  useEffect(() => {
    if (!lastUpdated) return undefined;
    const id = window.setInterval(() => setTick((t) => t + 1), 30_000);
    return () => window.clearInterval(id);
  }, [lastUpdated]);

  useEffect(() => {
    if (!dialogOpen) return undefined;
    inputRef.current?.focus();

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setDialogOpen(false);
        triggerBtnRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [dialogOpen]);

  const freshness = dataHealth?.freshness || 'historical';
  const universeDegraded = Boolean(dataHealth?.universeDegraded);

  const statusColor = isDisconnected
    ? 'var(--red)'
    : isConnecting || isScanning || isScanError || freshness === 'stale'
      ? 'var(--yellow)'
      : 'var(--green)';

  const badgeLabel = universeDegraded
    ? 'DATA DEGRADED'
    : freshness === 'stale'
      ? 'STALE'
      : isSnapshot
        ? 'SNAPSHOT'
        : freshness === 'delayed'
          ? 'DELAYED DATA'
          : 'DAILY DATA';

  const statusLabel = isSnapshot
    ? isScanError
      ? 'Snapshot Error'
      : 'Snapshot Sync (60s)'
    : isDisconnected
      ? 'Disconnected'
      : isConnecting
        ? 'Connecting…'
        : isScanning
          ? 'Connected · Scanning…'
          : isScanError || freshness === 'stale'
            ? 'Connected · Stale Data'
            : freshness === 'partially_validated'
              ? 'Connected · Partial Data'
              : freshness === 'delayed'
                ? 'Connected · Delayed Data'
                : freshness === 'unavailable'
                  ? 'Connected · Unavailable'
                  : 'Connected · Daily Data';
  const relativeAge = formatRelativeAge(lastUpdated);
  const exactTimestamp = lastUpdated
    ? lastUpdated.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })
    : '';

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!onConfigureBackend) return;
    const res = onConfigureBackend(draftUrl);
    if (!res?.ok) {
      setFormError(res?.error || 'Invalid URL');
      return;
    }
    setFormError('');
    setDialogOpen(false);
    triggerBtnRef.current?.focus();
  };

  const handleUseSnapshot = () => {
    if (!onConfigureBackend) return;
    onConfigureBackend('');
    setDraftUrl('');
    setFormError('');
    setDialogOpen(false);
    triggerBtnRef.current?.focus();
  };

  return (
    <>
      <motion.header
        initial={{ y: -24, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
        className="glass"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 1.25rem',
          minHeight: '64px',
          gap: '0.75rem',
          flexWrap: 'wrap',
          flexShrink: 0,
          zIndex: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <motion.div
            whileHover={{ rotate: 12, scale: 1.08 }}
            transition={{ type: 'spring', stiffness: 400, damping: 20 }}
            style={{
              display: 'grid',
              placeItems: 'center',
              width: '36px',
              height: '36px',
              borderRadius: '12px',
              background: 'linear-gradient(135deg, rgba(0, 212, 170, 0.22), rgba(99, 102, 241, 0.22))',
              border: '1px solid rgba(0, 212, 170, 0.35)',
            }}
          >
            <Zap color="var(--accent)" size={18} aria-hidden="true" />
          </motion.div>
          <h1 style={{ fontSize: '1.15rem', fontWeight: 700, letterSpacing: '-0.02em' }}>
            StockScreener
          </h1>
          <span
            title={
              isSnapshot
                ? 'Auto-polling GitHub Actions 5-min market snapshots every 60s'
                : 'Connected to live FastAPI WebSocket scanner (30s rescan)'
            }
            style={{
              fontSize: '0.65rem',
              fontWeight: 700,
              color: isSnapshot ? '#a5b4fc' : 'var(--accent)',
              background: isSnapshot ? 'var(--accent-2-dim)' : 'var(--accent-glow)',
              border: isSnapshot
                ? '1px solid rgba(99, 102, 241, 0.45)'
                : '1px solid rgba(0, 212, 170, 0.4)',
              padding: '3px 10px',
              borderRadius: 'var(--radius-pill)',
              letterSpacing: '0.08em',
              whiteSpace: 'nowrap',
            }}
          >
            {badgeLabel}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              padding: '0.4rem 0.9rem',
              borderRadius: 'var(--radius-pill)',
              background: 'rgba(255, 255, 255, 0.04)',
              border: '1px solid var(--border)',
            }}
          >
            <span style={{ position: 'relative', display: 'inline-flex', width: '9px', height: '9px' }}>
              {(isScanning || isSyncingFeed) && (
                <motion.span
                  animate={{ scale: [1, 2.1], opacity: [0.7, 0] }}
                  transition={{ repeat: Infinity, duration: 1.2, ease: 'easeOut' }}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    borderRadius: '50%',
                    backgroundColor: statusColor,
                  }}
                />
              )}
              <span
                style={{
                  width: '9px',
                  height: '9px',
                  borderRadius: '50%',
                  backgroundColor: statusColor,
                  boxShadow: `0 0 10px ${statusColor}`,
                }}
              />
            </span>

            <AnimatePresence mode="wait">
              <motion.span
                key={statusLabel}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.18 }}
                style={{
                  fontSize: '0.82rem',
                  color: 'var(--text-secondary)',
                  fontWeight: 500,
                }}
              >
                {statusLabel}
              </motion.span>
            </AnimatePresence>
          </div>

          <AnimatePresence>
            {relativeAge && (
              <motion.span
                initial={{ opacity: 0, x: 8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0 }}
                title={`Last updated: ${exactTimestamp}`}
                style={{
                  fontSize: '0.75rem',
                  color: 'var(--text-muted)',
                  fontVariantNumeric: 'tabular-nums',
                }}
              >
                Updated {relativeAge}
              </motion.span>
            )}
          </AnimatePresence>

          {isSnapshot && onRefresh && (
            <motion.button
              type="button"
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              onClick={onRefresh}
              disabled={isScanning || isSyncingFeed}
              aria-label="Refresh market snapshot"
              title="Reload latest GitHub snapshot"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                width: '34px',
                height: '34px',
                borderRadius: 'var(--radius-pill)',
                background: 'rgba(255, 255, 255, 0.05)',
                border: '1px solid var(--border)',
                color: 'var(--text-secondary)',
                cursor: isScanning || isSyncingFeed ? 'wait' : 'pointer',
                opacity: isScanning || isSyncingFeed ? 0.6 : 1,
              }}
            >
              <RefreshCw size={14} aria-hidden="true" />
            </motion.button>
          )}

          {onConfigureBackend && (
            <motion.button
              ref={triggerBtnRef}
              type="button"
              whileHover={{ scale: 1.03 }}
              whileTap={{ scale: 0.97 }}
              onClick={() => setDialogOpen(true)}
              aria-label="Connect live backend…"
              title="Connect a live FastAPI WebSocket backend for 30s streaming"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.4rem',
                minHeight: '34px',
                padding: '0 0.85rem',
                borderRadius: 'var(--radius-pill)',
                background: backendUrl ? 'var(--accent-glow)' : 'rgba(255, 255, 255, 0.05)',
                border: backendUrl
                  ? '1px solid rgba(0, 212, 170, 0.45)'
                  : '1px solid var(--border)',
                color: backendUrl ? 'var(--accent)' : 'var(--text-secondary)',
                fontSize: '0.76rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              <Radio size={13} aria-hidden="true" />
              <span>{backendUrl ? 'Backend Set…' : 'Live Feed…'}</span>
            </motion.button>
          )}
        </div>
      </motion.header>

      <AnimatePresence>
        {dialogOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => {
              setDialogOpen(false);
              triggerBtnRef.current?.focus();
            }}
            style={{
              position: 'fixed',
              inset: 0,
              background: 'rgba(3, 6, 14, 0.72)',
              backdropFilter: 'blur(8px)',
              display: 'grid',
              placeItems: 'center',
              padding: '1rem',
              zIndex: 50,
            }}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-labelledby="backend-dialog-title"
              initial={{ scale: 0.96, opacity: 0, y: 12 }}
              animate={{ scale: 1, opacity: 1, y: 0 }}
              exit={{ scale: 0.96, opacity: 0, y: 12 }}
              transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
              onClick={(e) => e.stopPropagation()}
              className="glass-panel"
              style={{
                width: '100%',
                maxWidth: '460px',
                padding: '1.5rem',
                display: 'flex',
                flexDirection: 'column',
                gap: '1rem',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <h2 id="backend-dialog-title" style={{ fontSize: '1.05rem', fontWeight: 700 }}>
                  Connect Live Backend
                </h2>
                <button
                  type="button"
                  aria-label="Close dialog"
                  onClick={() => {
                    setDialogOpen(false);
                    triggerBtnRef.current?.focus();
                  }}
                  style={{
                    width: '32px',
                    height: '32px',
                    borderRadius: 'var(--radius-pill)',
                    border: '1px solid var(--border)',
                    background: 'rgba(255, 255, 255, 0.05)',
                    color: 'var(--text-secondary)',
                    display: 'grid',
                    placeItems: 'center',
                    cursor: 'pointer',
                  }}
                >
                  <X size={15} aria-hidden="true" />
                </button>
              </div>

              <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                GitHub Pages auto-syncs scheduled 5-minute market snapshots every 60&nbsp;s. For
                30-second live WebSocket streaming, deploy <code style={{ color: 'var(--accent)' }}>main.py</code>{' '}
                (e.g. Render, Railway, or Fly.io) and enter its <code style={{ color: 'var(--accent)' }}>wss://</code> URL below.
              </p>

              <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                <label
                  htmlFor="live-backend-url"
                  style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--text-secondary)' }}
                >
                  WebSocket Backend URL
                </label>
                <input
                  ref={inputRef}
                  id="live-backend-url"
                  type="url"
                  inputMode="url"
                  spellCheck={false}
                  autoComplete="url"
                  value={draftUrl}
                  onChange={(e) => {
                    setDraftUrl(e.target.value);
                    if (formError) setFormError('');
                  }}
                  placeholder="wss://your-screener.onrender.com/ws…"
                  style={{
                    width: '100%',
                    padding: '0.7rem 0.9rem',
                    borderRadius: '12px',
                    border: '1px solid var(--border-strong)',
                    background: 'rgba(6, 9, 19, 0.85)',
                    color: 'var(--text-primary)',
                    fontSize: '16px',
                  }}
                />
                {formError && (
                  <p role="alert" style={{ fontSize: '0.78rem', color: 'var(--red)' }}>
                    {formError}
                  </p>
                )}

                <div style={{ display: 'flex', gap: '0.6rem', marginTop: '0.35rem', flexWrap: 'wrap' }}>
                  <button
                    type="submit"
                    style={{
                      flex: 1,
                      minHeight: '40px',
                      padding: '0.6rem 1rem',
                      borderRadius: '12px',
                      border: 'none',
                      background: 'linear-gradient(135deg, var(--accent), #10b981)',
                      color: '#04120e',
                      fontWeight: 700,
                      fontSize: '0.86rem',
                      cursor: 'pointer',
                    }}
                  >
                    Connect Live Stream
                  </button>
                  <button
                    type="button"
                    onClick={handleUseSnapshot}
                    style={{
                      minHeight: '40px',
                      padding: '0.6rem 1rem',
                      borderRadius: '12px',
                      border: '1px solid var(--border)',
                      background: 'rgba(255, 255, 255, 0.05)',
                      color: 'var(--text-secondary)',
                      fontWeight: 600,
                      fontSize: '0.84rem',
                      cursor: 'pointer',
                    }}
                  >
                    Use GitHub Feed
                  </button>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
