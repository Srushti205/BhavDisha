import { getDbStatus } from '../config/db.js';
import { getCedaRateLimitStatus } from '../connectors/cedaConnector.js';
import { CsvImportLog } from '../models/CsvImportLog.js';
import { DataAuditLog } from '../models/DataAuditLog.js';
import { MandiArrival } from '../models/MandiArrival.js';
import { MandiMaster } from '../models/MandiMaster.js';
import { MandiPrice } from '../models/MandiPrice.js';

export const DEFAULT_SOURCE_PRIORITY = ['data.gov.in', 'CEDA', 'MSAMB'];

function computeFreshnessLabel(priceDate, lastFetchSucceededRecently, source) {
  if (!priceDate) return 'Demo';
  if (source === 'MSAMB') {
    const daysOld = Math.floor((Date.now() - new Date(`${priceDate}T00:00:00Z`).getTime()) / 86400000);
    return daysOld > 5 ? 'Stale' : 'Imported';
  }
  const daysOld = Math.floor((Date.now() - new Date(`${priceDate}T00:00:00Z`).getTime()) / 86400000);
  if (daysOld > 5) return 'Stale';
  if (lastFetchSucceededRecently && daysOld <= 1) return 'Live';
  return 'Cached';
}

/**
 * Returns the latest validated (or highest-priority) price per target market
 * for BhavDisha's decision engine, with transparent source, date, and freshness.
 */
export async function getDecisionEngineRates({
  commodity = 'Onion',
  variety = null,
  sourcePriority = DEFAULT_SOURCE_PRIORITY,
} = {}) {
  const markets = await MandiMaster.find({ is_target_market: true }).lean();
  const latestSuccessLog = await DataAuditLog.findOne({
    status: { $in: ['success', 'partial'] },
  })
    .sort({ finished_at: -1 })
    .lean();

  const fetchedRecently =
    latestSuccessLog &&
    Date.now() - new Date(latestSuccessLog.finished_at).getTime() < 24 * 60 * 60 * 1000;

  const marketResults = [];

  for (const m of markets) {
    const query = {
      market: m.canonical_name,
      commodity,
      data_status: { $ne: 'rejected' },
    };
    if (variety) query.variety = variety;

    const candidates = await MandiPrice.find(query)
      .sort({ price_date: -1, fetched_at: -1 })
      .limit(20)
      .lean();

    if (candidates.length === 0) {
      marketResults.push({
        market_id: m.canonical_id,
        market: m.canonical_name,
        district: m.district,
        distance_km: m.distance_km,
        commodity,
        available: false,
        freshness_status: 'Demo',
        record: null,
      });
      continue;
    }

    const latestDate = candidates[0].price_date;
    const sameDateCandidates = candidates.filter((c) => c.price_date === latestDate);

    // Select according to configurable sourcePriority; prefer 'Red' for Onion if multiple varieties exist
    let selected = null;
    for (const src of sourcePriority) {
      const srcMatches = sameDateCandidates.filter((c) => c.source === src);
      if (srcMatches.length > 0) {
        selected =
          (!variety && commodity === 'Onion'
            ? srcMatches.find((c) => c.variety === 'Red')
            : null) || srcMatches[0];
        break;
      }
    }
    if (!selected) selected = sameDateCandidates[0];

    const latestArrival = await MandiArrival.findOne({
      market: m.canonical_name,
      commodity,
    })
      .sort({ arrival_date: -1 })
      .lean();

    const freshness_status = computeFreshnessLabel(
      selected.price_date,
      fetchedRecently,
      selected.source
    );

    marketResults.push({
      market_id: m.canonical_id,
      market: m.canonical_name,
      district: m.district,
      distance_km: m.distance_km,
      commodity,
      variety: selected.variety,
      min_price: selected.min_price,
      max_price: selected.max_price,
      modal_price: selected.modal_price,
      unit: selected.unit,
      price_date: selected.price_date,
      fetched_at: selected.fetched_at,
      source: selected.source,
      ingestion_method: selected.ingestion_method,
      data_status: selected.data_status,
      freshness_status,
      has_conflict: sameDateCandidates.some((c) => c.data_status === 'conflict'),
      agmarknet_overlap_with: selected.agmarknet_overlap_with || [],
      available_varieties: [...new Set(sameDateCandidates.map((c) => c.variety))],
      arrival_quantity: latestArrival?.arrival_quantity ?? null,
      arrival_unit: latestArrival?.unit ?? null,
      arrival_date: latestArrival?.arrival_date ?? null,
      available: true,
    });
  }

  return {
    commodity,
    source_priority: sourcePriority,
    markets: marketResults,
  };
}

/**
 * Returns comprehensive ingestion audit, coverage, and freshness status.
 */
export async function getIngestionStatus() {
  const sources = ['data.gov.in', 'CEDA', 'MSAMB'];
  const sourceSummaries = [];

  for (const source of sources) {
    const [lastLog, lastSuccess, latestDoc, totalCount, conflictCount] = await Promise.all([
      DataAuditLog.findOne({ source }).sort({ started_at: -1 }).lean(),
      DataAuditLog.findOne({ source, status: { $in: ['success', 'partial'] } })
        .sort({ finished_at: -1 })
        .lean(),
      MandiPrice.findOne({ source }).sort({ price_date: -1 }).lean(),
      MandiPrice.countDocuments({ source }),
      MandiPrice.countDocuments({ source, data_status: 'conflict' }),
    ]);

    const recentFetch =
      lastSuccess &&
      Date.now() - new Date(lastSuccess.finished_at).getTime() < 24 * 60 * 60 * 1000;

    sourceSummaries.push({
      source,
      freshness_status: computeFreshnessLabel(latestDoc?.price_date, recentFetch, source),
      last_attempt_at: lastLog?.started_at ?? null,
      last_successful_fetch: lastSuccess?.finished_at ?? null,
      latest_observation_date: latestDoc?.price_date ?? null,
      total_stored_records: totalCount,
      conflict_records: conflictCount,
      last_run: lastLog
        ? {
            status: lastLog.status,
            records_retrieved: lastLog.records_retrieved,
            records_inserted: lastLog.records_inserted,
            records_duplicate: lastLog.records_duplicate,
            records_rejected: lastLog.records_rejected,
            error_message: lastLog.error_message,
          }
        : null,
    });
  }

  // Actual historical coverage across all sources
  const distinctDates = await MandiPrice.distinct('price_date');
  distinctDates.sort();

  const [recentLogs, csvHistory, conflicts] = await Promise.all([
    DataAuditLog.find({}).sort({ started_at: -1 }).limit(15).lean(),
    CsvImportLog.find({}).sort({ uploaded_at: -1 }).limit(10).lean(),
    MandiPrice.find({ data_status: 'conflict' })
      .sort({ price_date: -1 })
      .limit(20)
      .select('-raw_payload')
      .lean(),
  ]);

  return {
    db_status: getDbStatus(),
    sources: sourceSummaries,
    coverage: {
      distinct_trading_days: distinctDates.length,
      earliest_date: distinctDates[0] ?? null,
      latest_date: distinctDates[distinctDates.length - 1] ?? null,
      target_days: 90,
      meets_90_day_target: distinctDates.length >= 90,
    },
    ceda_rate_limit: getCedaRateLimitStatus(),
    recent_audit_logs: recentLogs,
    csv_import_history: csvHistory,
    conflicts,
  };
}
