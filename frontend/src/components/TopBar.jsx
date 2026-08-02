import { Activity, Zap } from 'lucide-react';
import { motion } from 'framer-motion';

export function TopBar({ status, lastUpdated }) {
  const isScanning = status === 'scanning';
  const isError = status === 'error';

  return (
    <motion.header 
      initial={{ y: -50, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      className="glass"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 2rem',
        height: '64px',
        position: 'sticky',
        top: 0,
        zIndex: 10,
        borderBottom: '1px solid var(--border)'
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        <Zap color="var(--accent)" size={24} />
        <h1 style={{ fontSize: '1.2rem', fontWeight: 700, letterSpacing: '-0.02em' }}>StockScreener</h1>
        <div style={{
          fontSize: '0.65rem',
          fontWeight: 700,
          color: 'var(--accent)',
          background: 'var(--accent-glow)',
          border: '1px solid var(--accent)',
          padding: '2px 6px',
          borderRadius: '4px',
          letterSpacing: '0.1em'
        }}>LIVE</div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <motion.div 
            animate={{ 
              boxShadow: isScanning ? '0 0 12px var(--yellow)' : isError ? '0 0 12px var(--red)' : '0 0 8px var(--green)',
              opacity: isScanning ? [0.4, 1, 0.4] : 1
            }}
            transition={{ repeat: isScanning ? Infinity : 0, duration: 1 }}
            style={{
              width: '8px',
              height: '8px',
              borderRadius: '50%',
              backgroundColor: isScanning ? 'var(--yellow)' : isError ? 'var(--red)' : 'var(--green)'
            }}
          />
          <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
            {isScanning ? 'Scanning...' : isError ? 'Error' : 'Connected'}
          </span>
        </div>
        {lastUpdated && (
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
            Updated {lastUpdated.toLocaleTimeString()}
          </span>
        )}
      </div>
    </motion.header>
  );
}
