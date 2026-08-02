import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { SlidersHorizontal, ArrowDownAZ, LayoutDashboard } from 'lucide-react';

export function Sidebar({ filters, updateFilters, stats }) {
  const [localFilters, setLocalFilters] = useState(filters);

  // Sync when parent updates (e.g., initial load)
  useEffect(() => {
    setLocalFilters(filters);
  }, [filters]);

  const handleChange = (key, value) => {
    setLocalFilters(prev => ({ ...prev, [key]: value }));
  };

  const applyFilters = () => {
    updateFilters(localFilters);
  };

  return (
    <motion.aside 
      initial={{ x: -300, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
      className="glass-panel"
      style={{
        width: '320px',
        padding: '1.5rem',
        display: 'flex',
        flexDirection: 'column',
        gap: '2rem',
        overflowY: 'auto'
      }}
    >
      {/* Market Selector */}
      <section>
        <h2 style={sectionHeaderStyle}><LayoutDashboard size={14} /> Market</h2>
        <div style={{ display: 'flex', gap: '0.5rem', marginTop: '1rem' }}>
          <MarketButton 
            active={localFilters.market === 'NSE'} 
            onClick={() => { handleChange('market', 'NSE'); updateFilters({ ...localFilters, market: 'NSE' }); }}
            flag="🇮🇳" name="NSE India" sub="Nifty 500" 
          />
          <MarketButton 
            active={localFilters.market === 'NYSE'} 
            onClick={() => { handleChange('market', 'NYSE'); updateFilters({ ...localFilters, market: 'NYSE' }); }}
            flag="🇺🇸" name="US Market" sub="S&P 500" 
          />
        </div>
      </section>

      {/* Filters */}
      <section>
        <h2 style={sectionHeaderStyle}><SlidersHorizontal size={14} /> Filters</h2>
        
        <div style={filterGroupStyle}>
          <FilterSlider 
            label="Max P/E Ratio" 
            value={localFilters.pe_max} 
            min={1} max={100} 
            onChange={(v) => handleChange('pe_max', parseFloat(v))} 
          />
          <FilterSlider 
            label="Min Volume Ratio" 
            value={localFilters.volume_min} 
            min={1.0} max={10.0} step={0.1} suffix="×"
            onChange={(v) => handleChange('volume_min', parseFloat(v))} 
          />
          <FilterSlider 
            label="Min RSI" 
            value={localFilters.rsi_min} 
            min={1} max={99} 
            onChange={(v) => handleChange('rsi_min', parseFloat(v))} 
          />
        </div>

        <motion.button 
          whileHover={{ scale: 1.02, boxShadow: '0 0 15px var(--accent-glow)' }}
          whileTap={{ scale: 0.98 }}
          onClick={applyFilters}
          style={{
            width: '100%',
            padding: '0.75rem',
            marginTop: '1.5rem',
            background: 'linear-gradient(135deg, var(--accent), #009e7e)',
            color: '#000',
            border: 'none',
            borderRadius: '8px',
            fontWeight: 700,
            cursor: 'pointer',
            fontSize: '0.9rem'
          }}
        >
          Apply Filters
        </motion.button>
      </section>

      {/* Sorting */}
      <section>
        <h2 style={sectionHeaderStyle}><ArrowDownAZ size={14} /> Sorting</h2>
        <div style={{ display: 'flex', gap: '0.5rem', marginTop: '1rem' }}>
          <select 
            value={localFilters.sort_by}
            onChange={(e) => { handleChange('sort_by', e.target.value); updateFilters({ ...localFilters, sort_by: e.target.value }); }}
            style={selectStyle}
          >
            <option value="volume_ratio">Volume Ratio</option>
            <option value="rsi">RSI</option>
            <option value="pe_ratio">P/E Ratio</option>
            <option value="day_change_pct">Day Change %</option>
            <option value="market_cap">Market Cap</option>
          </select>
          <button 
            onClick={() => {
              const newOrder = localFilters.sort_order === 'desc' ? 'asc' : 'desc';
              handleChange('sort_order', newOrder);
              updateFilters({ ...localFilters, sort_order: newOrder });
            }}
            style={sortBtnStyle}
          >
            {localFilters.sort_order === 'desc' ? '↓ DESC' : '↑ ASC'}
          </button>
        </div>
      </section>

      {/* Stats */}
      <section style={{ marginTop: 'auto', paddingTop: '1rem', borderTop: '1px solid var(--border)' }}>
        <h2 style={sectionHeaderStyle}>Scan Stats</h2>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginTop: '1rem' }}>
          <StatBox label="Universe" value={stats?.total_universe || '—'} />
          <StatBox label="Scanned" value={stats?.total_scanned || '—'} />
        </div>
      </section>
    </motion.aside>
  );
}

// Subcomponents

function MarketButton({ active, onClick, flag, name, sub }) {
  return (
    <button 
      onClick={onClick}
      style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        padding: '0.75rem 0.5rem',
        background: active ? 'var(--accent-glow)' : 'var(--bg-surface)',
        border: `1px solid ${active ? 'var(--accent)' : 'var(--border)'}`,
        borderRadius: '8px',
        cursor: 'pointer',
        color: 'var(--text-primary)',
        transition: 'all 0.2s ease',
      }}
    >
      <span style={{ fontSize: '1.5rem', marginBottom: '0.25rem' }}>{flag}</span>
      <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>{name}</span>
      <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>{sub}</span>
    </button>
  );
}

function FilterSlider({ label, value, min, max, step = 1, suffix = '', onChange }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{label}</span>
        <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--accent)' }}>{value}{suffix}</span>
      </div>
      <input 
        type="range" 
        min={min} max={max} step={step} 
        value={value} 
        onChange={(e) => onChange(e.target.value)}
        style={{
          width: '100%',
          accentColor: 'var(--accent)',
          cursor: 'pointer'
        }}
      />
    </div>
  );
}

function StatBox({ label, value }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
      <span style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--accent)', fontFamily: 'JetBrains Mono' }}>{value}</span>
      <span style={{ fontSize: '0.65rem', textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-muted)' }}>{label}</span>
    </div>
  );
}

// Styles
const sectionHeaderStyle = {
  fontSize: '0.75rem',
  textTransform: 'uppercase',
  letterSpacing: '0.1em',
  color: 'var(--text-muted)',
  display: 'flex',
  alignItems: 'center',
  gap: '0.5rem'
};

const filterGroupStyle = {
  display: 'flex',
  flexDirection: 'column',
  gap: '1.25rem',
  marginTop: '1rem'
};

const selectStyle = {
  flex: 1,
  padding: '0.5rem',
  background: 'var(--bg-surface)',
  border: '1px solid var(--border)',
  color: 'var(--text-primary)',
  borderRadius: '6px',
  outline: 'none',
  fontSize: '0.8rem'
};

const sortBtnStyle = {
  padding: '0.5rem 0.75rem',
  background: 'var(--bg-surface)',
  border: '1px solid var(--border)',
  color: 'var(--accent)',
  borderRadius: '6px',
  cursor: 'pointer',
  fontSize: '0.75rem',
  fontWeight: 700
};
