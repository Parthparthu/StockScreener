import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { SlidersHorizontal, ArrowDownAZ, LayoutDashboard, ArrowUpDown, Sparkles } from 'lucide-react';

const sidebarVariants = {
  hidden: { x: -32, opacity: 0 },
  visible: {
    x: 0,
    opacity: 1,
    transition: {
      duration: 0.45,
      ease: [0.16, 1, 0.3, 1],
      staggerChildren: 0.06,
    },
  },
};

const sectionVariants = {
  hidden: { y: 12, opacity: 0 },
  visible: {
    y: 0,
    opacity: 1,
    transition: { duration: 0.35, ease: [0.16, 1, 0.3, 1] },
  },
};

export function Sidebar({ filters, updateFilters, stats }) {
  const [localFilters, setLocalFilters] = useState(filters);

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
      variants={sidebarVariants}
      initial="hidden"
      animate="visible"
      className="glass-panel sidebar-panel"
    >
      {/* Market Selector */}
      <motion.section variants={sectionVariants}>
        <h2 style={sectionHeaderStyle}>
          <LayoutDashboard size={14} /> Market
        </h2>
        <div
          style={{
            display: 'flex',
            gap: '0.5rem',
            marginTop: '0.85rem',
            padding: '0.3rem',
            borderRadius: '18px',
            background: 'rgba(255, 255, 255, 0.03)',
            border: '1px solid var(--border)',
          }}
        >
          <MarketButton
            active={localFilters.market === 'NSE'}
            onClick={() => {
              handleChange('market', 'NSE');
              updateFilters({ ...localFilters, market: 'NSE' });
            }}
            flag="🇮🇳"
            name="NSE India"
            sub="Nifty 500"
          />
          <MarketButton
            active={localFilters.market === 'NYSE'}
            onClick={() => {
              handleChange('market', 'NYSE');
              updateFilters({ ...localFilters, market: 'NYSE' });
            }}
            flag="🇺🇸"
            name="US Market"
            sub="S&P 500"
          />
        </div>
      </motion.section>

      {/* Filters */}
      <motion.section variants={sectionVariants}>
        <h2 style={sectionHeaderStyle}>
          <SlidersHorizontal size={14} /> Filters
        </h2>

        <div style={filterGroupStyle}>
          <FilterSlider
            id="filter-pe-max"
            label="Max P/E Ratio"
            value={localFilters.pe_max}
            min={1}
            max={100}
            onChange={(v) => handleChange('pe_max', parseFloat(v))}
          />
          <FilterSlider
            id="filter-volume-min"
            label="Min Volume Ratio"
            value={localFilters.volume_min}
            min={1.0}
            max={10.0}
            step={0.1}
            suffix="×"
            onChange={(v) => handleChange('volume_min', parseFloat(v))}
          />
          <FilterSlider
            id="filter-rsi-min"
            label="Min RSI"
            value={localFilters.rsi_min}
            min={1}
            max={99}
            onChange={(v) => handleChange('rsi_min', parseFloat(v))}
          />
        </div>

        <motion.button
          type="button"
          whileHover={{ scale: 1.02, boxShadow: '0 8px 24px rgba(0, 212, 170, 0.3)' }}
          whileTap={{ scale: 0.97 }}
          transition={{ type: 'spring', stiffness: 450, damping: 24 }}
          onClick={applyFilters}
          style={{
            width: '100%',
            padding: '0.8rem 1rem',
            marginTop: '1.35rem',
            background: 'linear-gradient(135deg, var(--accent), #10b981)',
            color: '#04120e',
            border: 'none',
            borderRadius: '14px',
            fontWeight: 700,
            cursor: 'pointer',
            fontSize: '0.88rem',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '0.5rem',
            boxShadow: '0 4px 16px rgba(0, 212, 170, 0.2)',
          }}
        >
          <Sparkles size={15} />
          Apply Filters
        </motion.button>
      </motion.section>

      {/* Sorting */}
      <motion.section variants={sectionVariants}>
        <h2 style={sectionHeaderStyle}>
          <ArrowDownAZ size={14} /> Sorting
        </h2>
        <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.85rem' }}>
          <select
            aria-label="Sort results by"
            value={localFilters.sort_by}
            onChange={(e) => {
              handleChange('sort_by', e.target.value);
              updateFilters({ ...localFilters, sort_by: e.target.value });
            }}
            style={selectStyle}
          >
            <option value="volume_ratio" style={optionStyle}>Volume Ratio</option>
            <option value="rsi" style={optionStyle}>RSI</option>
            <option value="pe_ratio" style={optionStyle}>P/E Ratio</option>
            <option value="day_change_pct" style={optionStyle}>Day Change %</option>
            <option value="market_cap" style={optionStyle}>Market Cap</option>
            <option value="price" style={optionStyle}>Price</option>
          </select>
          <motion.button
            type="button"
            whileHover={{ scale: 1.04 }}
            whileTap={{ scale: 0.94 }}
            aria-label={`Sort order: ${localFilters.sort_order === 'desc' ? 'descending' : 'ascending'}`}
            onClick={() => {
              const newOrder = localFilters.sort_order === 'desc' ? 'asc' : 'desc';
              handleChange('sort_order', newOrder);
              updateFilters({ ...localFilters, sort_order: newOrder });
            }}
            style={sortBtnStyle}
          >
            <motion.span
              animate={{ rotate: localFilters.sort_order === 'asc' ? 180 : 0 }}
              transition={{ type: 'spring', stiffness: 300, damping: 20 }}
              style={{ display: 'inline-flex' }}
            >
              <ArrowUpDown size={13} />
            </motion.span>
            {localFilters.sort_order === 'desc' ? 'DESC' : 'ASC'}
          </motion.button>
        </div>
      </motion.section>

      {/* Stats */}
      <motion.section
        variants={sectionVariants}
        style={{ marginTop: 'auto', paddingTop: '1rem', borderTop: '1px solid var(--border)' }}
      >
        <h2 style={sectionHeaderStyle}>Scan Stats</h2>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem', marginTop: '0.85rem' }}>
          <StatBox label="Universe" value={stats?.total_universe || '—'} />
          <StatBox label="Scanned" value={stats?.total_scanned || '—'} />
        </div>
      </motion.section>
    </motion.aside>
  );
}

function MarketButton({ active, onClick, flag, name, sub }) {
  return (
    <motion.button
      type="button"
      aria-pressed={active}
      whileTap={{ scale: 0.97 }}
      onClick={onClick}
      style={{
        position: 'relative',
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        padding: '0.7rem 0.5rem',
        background: 'transparent',
        border: 'none',
        borderRadius: '14px',
        cursor: 'pointer',
        color: 'var(--text-primary)',
        zIndex: 1,
      }}
    >
      {active && (
        <motion.div
          layoutId="activeMarketPill"
          transition={{ type: 'spring', stiffness: 420, damping: 30 }}
          style={{
            position: 'absolute',
            inset: 0,
            borderRadius: '14px',
            background: 'var(--accent-glow)',
            border: '1px solid rgba(0, 212, 170, 0.55)',
            boxShadow: '0 4px 16px rgba(0, 212, 170, 0.14)',
            zIndex: -1,
          }}
        />
      )}
      <span aria-hidden="true" style={{ fontSize: '1.35rem', marginBottom: '0.2rem' }}>{flag}</span>
      <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>{name}</span>
      <span style={{ fontSize: '0.66rem', color: 'var(--text-muted)' }}>{sub}</span>
    </motion.button>
  );
}

function FilterSlider({ id, label, value, min, max, step = 1, suffix = '', onChange }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <label htmlFor={id} style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
          {label}
        </label>
        <span
          style={{
            fontSize: '0.8rem',
            fontWeight: 700,
            color: 'var(--accent)',
            background: 'var(--accent-glow)',
            padding: '2px 10px',
            borderRadius: 'var(--radius-pill)',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {value}{suffix}
        </span>
      </div>
      <input
        id={id}
        className="modern-slider"
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

function StatBox({ label, value }) {
  return (
    <motion.div
      whileHover={{ y: -2 }}
      transition={{ type: 'spring', stiffness: 400, damping: 25 }}
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '0.2rem',
        padding: '0.75rem 0.9rem',
        borderRadius: 'var(--radius-card)',
        background: 'rgba(255, 255, 255, 0.03)',
        border: '1px solid var(--border)',
      }}
    >
      <motion.span
        key={String(value)}
        initial={{ opacity: 0.5, y: 2 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        style={{
          fontSize: '1.15rem',
          fontWeight: 700,
          color: 'var(--accent)',
          fontFamily: 'JetBrains Mono, monospace',
          fontVariantNumeric: 'tabular-nums',
        }}
      >
        {value}
      </motion.span>
      <span
        style={{
          fontSize: '0.65rem',
          textTransform: 'uppercase',
          letterSpacing: '0.06em',
          color: 'var(--text-muted)',
        }}
      >
        {label}
      </span>
    </motion.div>
  );
}

const sectionHeaderStyle = {
  fontSize: '0.72rem',
  textTransform: 'uppercase',
  letterSpacing: '0.1em',
  color: 'var(--text-muted)',
  display: 'flex',
  alignItems: 'center',
  gap: '0.45rem',
};

const filterGroupStyle = {
  display: 'flex',
  flexDirection: 'column',
  gap: '1.15rem',
  marginTop: '0.9rem',
};

const selectStyle = {
  flex: 1,
  minHeight: '38px',
  padding: '0.5rem 0.75rem',
  backgroundColor: '#0e1526',
  border: '1px solid var(--border)',
  color: '#f8fafc',
  borderRadius: '12px',
  fontSize: '0.82rem',
  cursor: 'pointer',
};

const optionStyle = {
  backgroundColor: '#0e1526',
  color: '#f8fafc',
};

const sortBtnStyle = {
  minHeight: '38px',
  padding: '0.5rem 0.85rem',
  background: 'rgba(255, 255, 255, 0.04)',
  border: '1px solid var(--border)',
  color: 'var(--accent)',
  borderRadius: '12px',
  cursor: 'pointer',
  fontSize: '0.75rem',
  fontWeight: 700,
  display: 'inline-flex',
  alignItems: 'center',
  gap: '0.35rem',
};
