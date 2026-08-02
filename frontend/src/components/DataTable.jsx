import { motion, AnimatePresence } from 'framer-motion';

export function DataTable({ results, market, status }) {
  const currency = market === 'NSE' ? '₹' : '$';

  if (results.length === 0 && status !== 'scanning') {
    return (
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', color: 'var(--text-muted)' }}>
        <span style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔍</span>
        <h3>No stocks match your filters</h3>
        <p>Try relaxing the thresholds in the sidebar.</p>
      </div>
    );
  }

  return (
    <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      <div style={{ padding: '1.5rem', borderBottom: '1px solid var(--border)' }}>
        <h2 style={{ fontSize: '1.1rem', margin: 0 }}>Top Opportunities: {market === 'NSE' ? 'Nifty 500' : 'S&P 500'}</h2>
        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{results.length} results</span>
      </div>
      
      <div style={{ flex: 1, overflow: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '800px' }}>
          <thead style={{ position: 'sticky', top: 0, background: 'var(--bg-panel)', zIndex: 1, backdropFilter: 'blur(12px)' }}>
            <tr>
              <Th align="left">#</Th>
              <Th align="left">Ticker</Th>
              <Th align="right">Price</Th>
              <Th align="right">Change</Th>
              <Th align="right">P/E</Th>
              <Th align="right">Vol Ratio</Th>
              <Th align="right">RSI</Th>
              <Th align="right">Mkt Cap</Th>
              <Th align="left">Sector</Th>
            </tr>
          </thead>
          <tbody>
            <AnimatePresence mode="popLayout">
              {results.map((stock, i) => (
                <Row key={stock.ticker} stock={stock} idx={i} currency={currency} />
              ))}
            </AnimatePresence>
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Th({ children, align = 'left' }) {
  return (
    <th style={{
      padding: '0.75rem 1rem',
      textAlign: align,
      fontSize: '0.75rem',
      textTransform: 'uppercase',
      letterSpacing: '0.1em',
      color: 'var(--text-muted)',
      borderBottom: '1px solid var(--border)'
    }}>
      {children}
    </th>
  );
}

function Row({ stock, idx, currency }) {
  const rank = stock.rank || idx + 1;
  const isTop3 = rank <= 3;

  return (
    <motion.tr
      layout
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.95 }}
      transition={{ duration: 0.3, delay: Math.min(idx * 0.05, 0.5) }}
      whileHover={{ backgroundColor: 'var(--bg-surface)' }}
      style={{
        borderBottom: '1px solid var(--border)',
        fontFamily: 'JetBrains Mono, monospace',
        fontSize: '0.85rem'
      }}
    >
      <Td align="left">
        <span style={{
          display: 'inline-block',
          padding: '2px 8px',
          borderRadius: '4px',
          background: isTop3 ? 'linear-gradient(135deg, var(--accent), var(--accent-2))' : 'var(--bg-surface)',
          color: isTop3 ? '#000' : 'var(--text-secondary)',
          fontWeight: 700
        }}>{rank}</span>
      </Td>
      <Td align="left">
        <strong style={{ color: 'var(--text-primary)', fontFamily: 'Inter' }}>{stock.ticker.replace('.NS', '')}</strong>
      </Td>
      <Td align="right">{currency}{stock.price?.toFixed(2) || '—'}</Td>
      <Td align="right">
        <span style={{ color: stock.day_change_pct > 0 ? 'var(--green)' : stock.day_change_pct < 0 ? 'var(--red)' : 'var(--text-muted)' }}>
          {stock.day_change_pct > 0 ? '+' : ''}{stock.day_change_pct?.toFixed(2)}%
        </span>
      </Td>
      <Td align="right">{stock.pe_ratio?.toFixed(1) || '—'}</Td>
      <Td align="right">
        <span style={{
          color: stock.volume_ratio >= 3 ? 'var(--green)' : 'var(--text-primary)',
          fontWeight: stock.volume_ratio >= 3 ? 700 : 400
        }}>
          {stock.volume_ratio?.toFixed(2)}×
        </span>
      </Td>
      <Td align="right">
        <span style={{
          color: stock.rsi >= 70 ? 'var(--red)' : stock.rsi <= 30 ? 'var(--green)' : 'var(--text-primary)'
        }}>
          {stock.rsi?.toFixed(1) || '—'}
        </span>
      </Td>
      <Td align="right">
        {stock.market_cap ? formatMarketCap(stock.market_cap, currency) : '—'}
      </Td>
      <Td align="left">
        <span style={{
          fontFamily: 'Inter',
          fontSize: '0.75rem',
          padding: '2px 8px',
          background: 'var(--bg-surface)',
          borderRadius: '12px',
          color: 'var(--text-secondary)',
          whiteSpace: 'nowrap'
        }}>
          {stock.sector || 'N/A'}
        </span>
      </Td>
    </motion.tr>
  );
}

function Td({ children, align = 'left' }) {
  return (
    <td style={{
      padding: '0.85rem 1rem',
      textAlign: align,
      whiteSpace: 'nowrap'
    }}>
      {children}
    </td>
  );
}

function formatMarketCap(n, currency) {
  if (n >= 1e12) return currency + (n / 1e12).toFixed(2) + 'T';
  if (n >= 1e9)  return currency + (n / 1e9).toFixed(2) + 'B';
  if (n >= 1e6)  return currency + (n / 1e6).toFixed(2) + 'M';
  return currency + Number(n).toLocaleString();
}
