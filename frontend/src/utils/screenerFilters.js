const VALID_SORT_KEYS = new Set([
  'volume_ratio',
  'rsi',
  'pe_ratio',
  'day_change_pct',
  'market_cap',
  'price',
]);

/**
 * Filter stocks using the same rules as app/analytics/screener.py:
 *   - rejected records never pass
 *   - pe_ratio, volume_ratio, and rsi must be present (non-null/finite)
 *   - non-positive P/E (<= 0) is excluded by default
 *   - pe_ratio <= pe_max, volume_ratio >= volume_min, rsi >= rsi_min
 */
export function applyFilters(
  stocks,
  { pe_max = 20.0, volume_min = 2.0, rsi_min = 50.0, exclude_non_positive_pe = true } = {},
) {
  if (!Array.isArray(stocks)) return [];

  return stocks.filter((stock) => {
    if (stock?.validation_status === 'rejected') return false;

    const pe = stock?.pe_ratio;
    const volRatio = stock?.volume_ratio;
    const rsi = stock?.rsi;

    if (pe == null || volRatio == null || rsi == null) return false;
    if (exclude_non_positive_pe && pe <= 0) return false;
    if (pe > pe_max) return false;
    if (volRatio < volume_min) return false;
    if (rsi < rsi_min) return false;
    return true;
  });
}

/**
 * Sort filtered stocks and return top N with 1-based rank, matching screener/filters.py.
 */
export function rankStocks(
  stocks,
  { sort_by = 'volume_ratio', sort_order = 'desc', top_n = 20 } = {},
) {
  const sortKey = VALID_SORT_KEYS.has(sort_by) ? sort_by : 'volume_ratio';
  const descending = String(sort_order).toLowerCase() !== 'asc';

  const sorted = [...stocks].sort((a, b) => {
    const va = a?.[sortKey];
    const vb = b?.[sortKey];

    const aNull = va == null || Number.isNaN(va);
    const bNull = vb == null || Number.isNaN(vb);

    if (aNull && bNull) return 0;
    if (aNull) return 1;
    if (bNull) return -1;

    return descending ? vb - va : va - vb;
  });

  return sorted.slice(0, top_n).map((stock, idx) => ({
    ...stock,
    rank: idx + 1,
  }));
}
