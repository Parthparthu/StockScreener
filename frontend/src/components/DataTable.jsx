import { motion, AnimatePresence } from 'framer-motion';
import { SearchX, ArrowUp, ArrowDown } from 'lucide-react';

export function DataTable({ results, market, status, sortBy, sortOrder, onSort }) {
  const currency = market === 'NSE' ? '₹' : '$';

  if (results.length === 0 && status !== 'scanning') {
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.96 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
        className="glass-panel"
        style={{
          flex: 1,
          width: '100%',
          minWidth: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexDirection: 'column',
          gap: '0.75rem',
          padding: '2rem',
          color: 'var(--text-muted)',
          textAlign: 'center',
        }}
      >
        <motion.div
          initial={{ scale: 0.8 }}
          animate={{ scale: 1 }}
          transition={{ type: 'spring', stiffness: 300, damping: 18 }}
          style={{
            width: '64px',
            height: '64px',
            borderRadius: '20px',
            background: 'rgba(255, 255, 255, 0.04)',
            border: '1px solid var(--border)',
            display: 'grid',
            placeItems: 'center',
            color: 'var(--accent)',
          }}
        >
          <SearchX size={28} />
        </motion.div>
        <h3 style={{ color: 'var(--text-primary)', fontWeight: 600 }}>No stocks match your filters</h3>
        <p style={{ fontSize: '0.88rem', maxWidth: '320px' }}>
          Try relaxing the P/E, Volume Ratio, or RSI thresholds in the sidebar.
        </p>
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
      className="glass-panel"
      style={{ flex: 1, width: '100%', minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden', minHeight: 0 }}
    >
      <div
        style={{
          padding: '1.25rem 1.5rem',
          borderBottom: '1px solid var(--border)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '1rem',
        }}
      >
        <div>
          <h2 style={{ fontSize: '1.08rem', fontWeight: 700, margin: 0 }}>
            Top Opportunities: {market === 'NSE' ? 'Nifty 500' : 'S&P 500'}
          </h2>
        </div>
        <motion.span
          key={results.length}
          initial={{ scale: 0.9, opacity: 0.6 }}
          animate={{ scale: 1, opacity: 1 }}
          style={{
            fontSize: '0.78rem',
            fontWeight: 600,
            color: 'var(--accent)',
            background: 'var(--accent-glow)',
            border: '1px solid rgba(0, 212, 170, 0.3)',
            padding: '4px 12px',
            borderRadius: 'var(--radius-pill)',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {results.length} results
        </motion.span>
      </div>

      <div className="table-scroll">
        <table className="screener-table">
          <thead
            style={{
              position: 'sticky',
              top: 0,
              background: 'rgba(13, 19, 34, 0.92)',
              backdropFilter: 'blur(12px)',
              zIndex: 2,
            }}
          >
            <tr>
              <Th align="left">#</Th>
              <Th align="left">Ticker</Th>
              <Th align="right" sortKey="price" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>Price</Th>
              <Th align="right" sortKey="day_change_pct" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>Change</Th>
              <Th align="right" sortKey="pe_ratio" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>P/E</Th>
              <Th align="right" sortKey="volume_ratio" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>Vol Ratio</Th>
              <Th align="right" sortKey="rsi" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>RSI</Th>
              <Th align="right" sortKey="market_cap" sortBy={sortBy} sortOrder={sortOrder} onSort={onSort}>Mkt Cap</Th>
              <Th align="left">Sector</Th>
            </tr>
          </thead>
          <tbody>
            <AnimatePresence>
              {results.map((stock, i) => (
                <Row key={stock.ticker} stock={stock} idx={i} currency={currency} />
              ))}
            </AnimatePresence>
          </tbody>
        </table>
      </div>
    </motion.div>
  );
}

function Th({ children, align = 'left', sortKey, sortBy, sortOrder, onSort }) {
  const isSortable = Boolean(sortKey && onSort);
  const isActive = isSortable && sortBy === sortKey;

  return (
    <th
      style={{
        padding: '0.75rem 0.75rem',
        textAlign: align,
        fontSize: '0.7rem',
        textTransform: 'uppercase',
        letterSpacing: '0.09em',
        color: isActive ? 'var(--accent)' : 'var(--text-muted)',
        borderBottom: '1px solid var(--border)',
      }}
    >
      {isSortable ? (
        <button
          type="button"
          onClick={() => onSort(sortKey)}
          style={{
            background: isActive ? 'rgba(0, 212, 170, 0.1)' : 'transparent',
            border: 'none',
            borderRadius: '8px',
            color: 'inherit',
            font: 'inherit',
            textTransform: 'inherit',
            letterSpacing: 'inherit',
            cursor: 'pointer',
            padding: '4px 8px',
            margin: '-4px -8px',
            display: 'inline-flex',
            alignItems: 'center',
            gap: '0.25rem',
            transition: 'background-color 0.15s ease, color 0.15s ease',
          }}
        >
          {children}
          {isActive && (sortOrder === 'asc' ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
        </button>
      ) : (
        children
      )}
    </th>
  );
}

function Row({ stock, idx, currency }) {
  const rank = stock.rank || idx + 1;
  const isTop3 = rank <= 3;

  return (
    <motion.tr
      layout
      className="screener-row"
      initial={{ opacity: 0, y: 14, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -8, scale: 0.98 }}
      transition={{
        duration: 0.28,
        delay: Math.min(idx * 0.025, 0.3),
        ease: [0.16, 1, 0.3, 1],
      }}
      style={{
        fontFamily: 'JetBrains Mono, monospace',
        fontSize: '0.84rem',
      }}
    >
      <Td align="left">
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            minWidth: '28px',
            padding: '3px 9px',
            borderRadius: 'var(--radius-pill)',
            background: isTop3
              ? 'linear-gradient(135deg, var(--accent), var(--accent-2))'
              : 'rgba(255, 255, 255, 0.06)',
            color: isTop3 ? '#04120e' : 'var(--text-secondary)',
            fontWeight: 700,
            fontSize: '0.78rem',
          }}
        >
          {rank}
        </span>
      </Td>
      <Td align="left">
        <strong style={{ color: 'var(--text-primary)', fontFamily: 'Inter, sans-serif', fontWeight: 600 }}>
          {stock.ticker.replace('.NS', '')}
        </strong>
      </Td>
      <Td align="right">{stock.price != null ? `${currency}${stock.price.toFixed(2)}` : '—'}</Td>
      <Td align="right">
        {stock.day_change_pct != null ? (
          <span
            style={{
              color:
                stock.day_change_pct > 0
                  ? 'var(--green)'
                  : stock.day_change_pct < 0
                    ? 'var(--red)'
                    : 'var(--text-muted)',
              fontWeight: 600,
            }}
          >
            {stock.day_change_pct > 0 ? '+' : ''}
            {stock.day_change_pct.toFixed(2)}%
          </span>
        ) : (
          '—'
        )}
      </Td>
      <Td align="right">{stock.pe_ratio != null ? stock.pe_ratio.toFixed(1) : '—'}</Td>
      <Td align="right">
        {stock.volume_ratio != null ? (
          <span
            style={{
              color: stock.volume_ratio >= 3 ? 'var(--green)' : 'var(--text-primary)',
              fontWeight: stock.volume_ratio >= 3 ? 700 : 400,
            }}
          >
            {stock.volume_ratio.toFixed(2)}×
          </span>
        ) : (
          '—'
        )}
      </Td>
      <Td align="right">
        {stock.rsi != null ? (
          <span
            style={{
              color:
                stock.rsi >= 70
                  ? 'var(--red)'
                  : stock.rsi <= 30
                    ? 'var(--green)'
                    : 'var(--text-primary)',
            }}
          >
            {stock.rsi.toFixed(1)}
          </span>
        ) : (
          '—'
        )}
      </Td>
      <Td align="right">
        {stock.market_cap ? formatMarketCap(stock.market_cap, currency) : '—'}
      </Td>
      <Td align="left">
        <span
          style={{
            fontFamily: 'Inter, sans-serif',
            fontSize: '0.74rem',
            padding: '4px 10px',
            background: 'rgba(255, 255, 255, 0.05)',
            border: '1px solid var(--border)',
            borderRadius: 'var(--radius-pill)',
            color: 'var(--text-secondary)',
            whiteSpace: 'nowrap',
          }}
        >
          {stock.sector || 'N/A'}
        </span>
      </Td>
    </motion.tr>
  );
}

function Td({ children, align = 'left' }) {
  return (
    <td
      style={{
        padding: '0.82rem 0.75rem',
        textAlign: align,
        whiteSpace: 'nowrap',
        fontVariantNumeric: 'tabular-nums',
      }}
    >
      {children}
    </td>
  );
}

function formatMarketCap(n, currency) {
  if (n >= 1e12) return currency + (n / 1e12).toFixed(2) + 'T';
  if (n >= 1e9) return currency + (n / 1e9).toFixed(2) + 'B';
  if (n >= 1e6) return currency + (n / 1e6).toFixed(2) + 'M';
  return currency + Number(n).toLocaleString();
}
