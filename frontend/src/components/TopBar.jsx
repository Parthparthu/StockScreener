import { Zap } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

export function TopBar({ status, lastUpdated }) {
  const isScanning = status === 'scanning';
  const isError = status === 'error';

  const statusColor = isScanning
    ? 'var(--yellow)'
    : isError
      ? 'var(--red)'
      : 'var(--green)';

  const statusLabel = isScanning
    ? 'Scanning…'
    : isError
      ? 'Disconnected'
      : 'Connected';

  return (
    <motion.header
      initial={{ y: -24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
      className="glass"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 1.5rem',
        height: '64px',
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
          <Zap color="var(--accent)" size={18} />
        </motion.div>
        <h1 style={{ fontSize: '1.15rem', fontWeight: 700, letterSpacing: '-0.02em' }}>
          StockScreener
        </h1>
        <span
          style={{
            fontSize: '0.65rem',
            fontWeight: 700,
            color: 'var(--accent)',
            background: 'var(--accent-glow)',
            border: '1px solid rgba(0, 212, 170, 0.4)',
            padding: '3px 10px',
            borderRadius: 'var(--radius-pill)',
            letterSpacing: '0.1em',
          }}
        >
          LIVE
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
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
            {isScanning && (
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
          {lastUpdated && (
            <motion.span
              initial={{ opacity: 0, x: 8 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0 }}
              style={{
                fontSize: '0.75rem',
                color: 'var(--text-muted)',
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              Updated {lastUpdated.toLocaleTimeString()}
            </motion.span>
          )}
        </AnimatePresence>
      </div>
    </motion.header>
  );
}
