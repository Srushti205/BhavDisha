import {
  resolveCommodity,
  resolveCommodityByCedaId,
  resolveMarket,
  resolveMarketByCedaId,
  resolveVariety,
} from './masterData.js';

const CONFIRMED_PRICE_UNITS = new Set([
  'inr/quintal',
  'rs/quintal',
  'rs./quintal',
  'rupees/quintal',
  'quintal',
  'inr/qtl',
]);

/**
 * Parses DD/MM/YYYY, DD-MM-YYYY, or YYYY-MM-DD into YYYY-MM-DD.
 * Returns null if invalid.
 */
export function normalizeDate(raw) {
  if (!raw) return null;
  const s = String(raw).trim();

  // YYYY-MM-DD or ISO timestamp
  const isoMatch = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (isoMatch) {
    const [, y, m, d] = isoMatch;
    return isValidYMD(Number(y), Number(m), Number(d)) ? `${y}-${m}-${d}` : null;
  }

  // DD/MM/YYYY or DD-MM-YYYY
  const dmyMatch = s.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
  if (dmyMatch) {
    const d = Number(dmyMatch[1]);
    const m = Number(dmyMatch[2]);
    const y = Number(dmyMatch[3]);
    if (!isValidYMD(y, m, d)) return null;
    return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  }

  return null;
}

function isValidYMD(year, month, day) {
  if (year < 2000 || year > 2100 || month < 1 || month > 12 || day < 1 || day > 31) {
    return false;
  }
  const dt = new Date(Date.UTC(year, month - 1, day));
  return (
    dt.getUTCFullYear() === year &&
    dt.getUTCMonth() === month - 1 &&
    dt.getUTCDate() === day
  );
}

export function normalizeUnit(rawUnit) {
  if (!rawUnit) return null;
  const cleaned = String(rawUnit).trim().toLowerCase().replace(/\s+/g, '');
  if (CONFIRMED_PRICE_UNITS.has(cleaned)) return 'INR/quintal';
  return null;
}

export function toNumber(val) {
  if (val === null || val === undefined || val === '') return NaN;
  if (typeof val === 'number') return val;
  const cleaned = String(val).replace(/,/g, '').trim();
  return Number(cleaned);
}

/**
 * Normalises a raw price record from any source ('data.gov.in', 'CEDA', 'MSAMB')
 * into the unified BhavDisha price schema.
 */
export function normalizePriceRecord(raw, { source, ingestion_method, fetched_at = new Date() }) {
  const rawMarket = raw.market ?? raw.apmc ?? raw.mandi ?? raw.market_name ?? '';
  const rawCommodity = raw.commodity ?? raw.commodity_name ?? '';
  const rawVariety = raw.variety ?? raw.variety_name ?? 'Other';

  const marketMatch =
    resolveMarket(rawMarket) ||
    (raw.market_id !== undefined ? resolveMarketByCedaId(raw.market_id) : null);
  const commodityMatch =
    resolveCommodity(rawCommodity) ||
    (raw.commodity_id !== undefined ? resolveCommodityByCedaId(raw.commodity_id) : null);

  const canonicalMarket = marketMatch
    ? marketMatch.canonical_name
    : String(rawMarket || (raw.market_id ? `CEDA#${raw.market_id}` : '')).trim();
  const canonicalCommodity = commodityMatch
    ? commodityMatch.canonical_name
    : String(rawCommodity).trim();
  const canonicalVariety = resolveVariety(canonicalCommodity, rawVariety);

  const priceDate = normalizeDate(
    raw.price_date ?? raw.arrival_date ?? raw.date ?? raw.reported_date
  );

  // data.gov.in and CEDA Agmarknet price endpoints report in Rs/Quintal
  const explicitUnit = raw.unit ?? raw.price_unit ?? (source === 'data.gov.in' || source === 'CEDA' ? 'Rs/Quintal' : null);
  const normalizedUnit = normalizeUnit(explicitUnit);

  const minPrice = toNumber(raw.min_price ?? raw.min ?? raw.minimum_price);
  const maxPrice = toNumber(raw.max_price ?? raw.max ?? raw.maximum_price);
  const modalPrice = toNumber(raw.modal_price ?? raw.modal ?? raw.average_price);

  const dedupKey =
    canonicalMarket && canonicalCommodity && priceDate
      ? `${canonicalMarket}|${canonicalCommodity}|${canonicalVariety}|${priceDate}`
      : null;

  return {
    state: String(raw.state ?? marketMatch?.state ?? 'Maharashtra').trim(),
    district: String(raw.district ?? marketMatch?.district ?? '').trim(),
    market: canonicalMarket,
    market_id: marketMatch?.canonical_id ?? null,
    market_raw: String(rawMarket).trim(),
    commodity: canonicalCommodity,
    commodity_raw: String(rawCommodity).trim(),
    variety: canonicalVariety,
    variety_raw: String(rawVariety).trim(),
    grade: raw.grade ? String(raw.grade).trim() : null,
    min_price: minPrice,
    max_price: maxPrice,
    modal_price: modalPrice,
    unit: normalizedUnit,
    unit_raw: explicitUnit ? String(explicitUnit).trim() : null,
    price_date: priceDate,
    fetched_at,
    source,
    ingestion_method,
    source_record_id: raw.source_record_id ? String(raw.source_record_id) : null,
    agmarknet_dedup_key: dedupKey,
    data_status: 'validated',
    raw_payload: raw,
    _isKnownMarket: Boolean(marketMatch),
    _isKnownCommodity: Boolean(commodityMatch),
  };
}
