import { MotionConfig, motion, AnimatePresence } from 'framer-motion';
import { useScreener } from './hooks/useScreener';
import { BackgroundScene } from './components/Scene';
import { TopBar } from './components/TopBar';
import { Sidebar } from './components/Sidebar';
import { DataTable } from './components/DataTable';
import './App.css';

function App() {
  const {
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
  } = useScreener();

  const handleSort = (column) => {
    const nextOrder =
      filters.sort_by === column && filters.sort_order === 'desc' ? 'asc' : 'desc';
    updateFilters({ sort_by: column, sort_order: nextOrder });
  };

  return (
    <MotionConfig reducedMotion="user">
      {/* Subtle Modern Ambient Backdrop */}
      <BackgroundScene status={status} />

      {/* App Shell */}
      <div className="app-shell">
        <TopBar
          status={status}
          connectionState={connectionState}
          lastUpdated={lastUpdated}
          mode={mode}
          backendUrl={backendUrl}
          isSyncingFeed={isSyncingFeed}
          dataHealth={dataHealth}
          onRefresh={refreshSnapshot}
          onConfigureBackend={configureBackend}
        />

        {/* Main Content Area */}
        <main className="app-main">
          <Sidebar
            filters={filters}
            updateFilters={updateFilters}
            stats={stats}
          />

          <div className="app-content">
            {/* Progress Bar (Visible only when scanning) */}
            <AnimatePresence>
              {status === 'scanning' && (
                <motion.div
                  initial={{ opacity: 0, y: -12, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -12, scale: 0.98 }}
                  transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
                  className="glass-panel"
                  style={{ padding: '1rem 1.25rem', borderRadius: '18px' }}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      marginBottom: '0.6rem',
                      fontSize: '0.84rem',
                    }}
                  >
                    <span style={{ color: 'var(--text-secondary)', fontVariantNumeric: 'tabular-nums' }}>
                      Scanning {stats.total_scanned} / {stats.total_universe} tickers…
                    </span>
                    <span
                      style={{
                        color: 'var(--accent)',
                        fontWeight: 700,
                        fontVariantNumeric: 'tabular-nums',
                      }}
                    >
                      {Math.round(progress * 100)}%
                    </span>
                  </div>
                  <div
                    style={{
                      height: '6px',
                      background: 'rgba(255, 255, 255, 0.06)',
                      borderRadius: 'var(--radius-pill)',
                      overflow: 'hidden',
                    }}
                  >
                    <motion.div
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: Math.max(0.02, Math.min(progress, 1)) }}
                      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
                      style={{
                        width: '100%',
                        height: '100%',
                        transformOrigin: 'left',
                        borderRadius: 'var(--radius-pill)',
                        background: 'linear-gradient(90deg, var(--accent), var(--accent-2))',
                        boxShadow: '0 0 12px rgba(0, 212, 170, 0.45)',
                      }}
                    />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Data Coverage & Freshness Bar */}
            {dataHealth.coverage && (
              <div
                className="glass-panel"
                style={{
                  padding: '0.6rem 1.1rem',
                  borderRadius: '14px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '0.65rem',
                  fontSize: '0.78rem',
                  color: 'var(--text-secondary)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                  <span style={{ fontWeight: 600, color: 'var(--text-primary)', fontVariantNumeric: 'tabular-nums' }}>
                    {dataHealth.coverage}
                  </span>
                  <span
                    style={{
                      padding: '2px 8px',
                      borderRadius: 'var(--radius-pill)',
                      background: dataHealth.universeDegraded
                        ? 'rgba(234, 179, 8, 0.16)'
                        : 'rgba(255, 255, 255, 0.06)',
                      border: dataHealth.universeDegraded
                        ? '1px solid rgba(234, 179, 8, 0.45)'
                        : '1px solid var(--border)',
                      color: dataHealth.universeDegraded ? 'var(--yellow)' : 'var(--text-secondary)',
                      textTransform: 'capitalize',
                    }}
                  >
                    {dataHealth.freshness.replace(/_/g, ' ')}
                    {dataHealth.universeDegraded ? ' · Fallback Universe' : ''}
                  </span>
                </div>
                <span style={{ color: 'var(--text-muted)', fontSize: '0.74rem' }}>
                  Research &amp; paper analysis only · Completed daily bars ({dataHealth.provider})
                </span>
              </div>
            )}

            {/* Data Table */}
            <DataTable
              results={results}
              market={filters.market}
              status={status}
              sortBy={filters.sort_by}
              sortOrder={filters.sort_order}
              onSort={handleSort}
            />
          </div>
        </main>

        {/* Error Toast */}
        <AnimatePresence>
          {errorMsg && (
            <motion.div
              role="status"
              aria-live="polite"
              initial={{ y: 40, opacity: 0, scale: 0.95 }}
              animate={{ y: 0, opacity: 1, scale: 1 }}
              exit={{ y: 40, opacity: 0, scale: 0.95 }}
              transition={{ type: 'spring', stiffness: 400, damping: 28 }}
              style={{
                position: 'fixed',
                bottom: '1.5rem',
                left: '50%',
                transform: 'translateX(-50%)',
                background: 'rgba(239, 68, 68, 0.92)',
                backdropFilter: 'blur(12px)',
                color: '#fff',
                padding: '0.75rem 1.5rem',
                borderRadius: 'var(--radius-pill)',
                fontWeight: 600,
                fontSize: '0.88rem',
                boxShadow: '0 12px 32px rgba(239, 68, 68, 0.38)',
                border: '1px solid rgba(255, 255, 255, 0.16)',
                zIndex: 100,
              }}
            >
              ⚠️ {errorMsg}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </MotionConfig>
  );
}

export default App;
