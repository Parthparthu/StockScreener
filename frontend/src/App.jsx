import React from 'react';
import { useScreener } from './hooks/useScreener';
import { BackgroundScene } from './components/Scene';
import { TopBar } from './components/TopBar';
import { Sidebar } from './components/Sidebar';
import { DataTable } from './components/DataTable';
import { motion, AnimatePresence } from 'framer-motion';

function App() {
  const {
    status,
    progress,
    stats,
    results,
    filters,
    errorMsg,
    lastUpdated,
    updateFilters
  } = useScreener();

  return (
    <>
      {/* 3D Background */}
      <BackgroundScene status={status} />

      {/* UI Overlay */}
      <div style={{
        position: 'relative',
        zIndex: 1,
        display: 'flex',
        flexDirection: 'column',
        height: '100vh',
      }}>
        <TopBar status={status} lastUpdated={lastUpdated} />

        {/* Main Content Area */}
        <main style={{
          display: 'flex',
          flex: 1,
          gap: '1.5rem',
          padding: '1.5rem',
          overflow: 'hidden'
        }}>
          <Sidebar 
            filters={filters} 
            updateFilters={updateFilters} 
            stats={stats} 
          />
          
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '1rem', minWidth: 0 }}>
            {/* Progress Bar (Visible only when scanning) */}
            <AnimatePresence>
              {status === 'scanning' && (
                <motion.div 
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  className="glass-panel"
                  style={{ padding: '1rem' }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem', fontSize: '0.85rem' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Scanning {stats.total_scanned} / {stats.total_universe} tickers...</span>
                    <span style={{ color: 'var(--accent)', fontWeight: 700 }}>{Math.round(progress * 100)}%</span>
                  </div>
                  <div style={{ height: '4px', background: 'var(--bg-surface)', borderRadius: '2px', overflow: 'hidden' }}>
                    <motion.div 
                      initial={{ width: 0 }}
                      animate={{ width: `${progress * 100}%` }}
                      transition={{ ease: "easeOut" }}
                      style={{ height: '100%', background: 'linear-gradient(90deg, var(--accent), var(--accent-2))' }}
                    />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Data Table */}
            <DataTable 
              results={results} 
              market={filters.market}
              status={status}
            />
          </div>
        </main>

        {/* Error Toast */}
        <AnimatePresence>
          {errorMsg && (
            <motion.div
              initial={{ y: 50, opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: 50, opacity: 0 }}
              style={{
                position: 'fixed',
                bottom: '2rem',
                left: '50%',
                transform: 'translateX(-50%)',
                background: 'var(--red)',
                color: '#fff',
                padding: '0.75rem 1.5rem',
                borderRadius: '8px',
                fontWeight: 600,
                boxShadow: '0 8px 32px rgba(239, 68, 68, 0.4)',
                zIndex: 100
              }}
            >
              ⚠️ {errorMsg}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </>
  );
}

export default App;
