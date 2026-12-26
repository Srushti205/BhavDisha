import crypto from 'crypto';
import { DataAuditLog } from '../models/DataAuditLog.js';
import { MandiArrival } from '../models/MandiArrival.js';
import { MandiPrice } from '../models/MandiPrice.js';
import {
  resolveCommodity,
  resolveCommodityByCedaId,
  resolveMarket,
  resolveMarketByCedaId,
} from './masterData.js';
import { normalizeDate, normalizePriceRecord, toNumber } from './normalizer.js';
import { validatePriceRecord } from './validator.js';

/**
 * Ingests raw price records from any source into mandi_prices with
 * normalisation, validation, duplicate prevention, and Agmarknet conflict detection.
 */
export async function ingestPriceRecords(
  rawRecords,
  {
    source,
    ingestion_method,
    operation = 'sync_prices',
    requireKnownMaster = true,
    fetchError = null,
  }
) {
  const run_id = crypto.randomUUID();
  const started_at = new Date();

  let records_inserted = 0;
  let records_duplicate = 0;
  let records_rejected = 0;
  let records_conflict = 0;
  let latest_observation_date = null;
  const rejected_samples = [];

  for (let i = 0; i < rawRecords.length; i += 1) {
    const raw = rawRecords[i];
    const normalized = normalizePriceRecord(raw, {
      source,
      ingestion_method,
      fetched_at: started_at,
    });

    const validation = validatePriceRecord(normalized, { requireKnownMaster });
    if (!validation.valid) {
      records_rejected += 1;
      if (rejected_samples.length < 25) {
        rejected_samples.push({
          row_number: i + 1,
          reason: validation.errors.join('; '),
          raw,
        });
      }
      continue;
    }

    if (!latest_observation_date || normalized.price_date > latest_observation_date) {
      latest_observation_date = normalized.price_date;
    }

    // Check exact duplicate for this source
    const existingSameSource = await MandiPrice.findOne({
      source: normalized.source,
      market: normalized.market,
      commodity: normalized.commodity,
      variety: normalized.variety,
      price_date: normalized.price_date,
    }).lean();

    if (existingSameSource) {
      records_duplicate += 1;
      continue;
    }

    // Check overlapping Agmarknet / cross-source records for the same market+commodity+variety+date
    const otherSourceDocs = await MandiPrice.find({
      source: { $ne: normalized.source },
      agmarknet_dedup_key: normalized.agmarknet_dedup_key,
    }).lean();

    if (otherSourceDocs.length > 0) {
      const overlapSources = otherSourceDocs.map((d) => d.source);
      normalized.agmarknet_overlap_with = overlapSources;

      const hasConflict = otherSourceDocs.some(
        (d) =>
          d.modal_price !== normalized.modal_price ||
          d.min_price !== normalized.min_price ||
          d.max_price !== normalized.max_price
      );

      if (hasConflict) {
        normalized.data_status = 'conflict';
        normalized.conflict_notes = `Differs from ${overlapSources.join(', ')} for ${normalized.agmarknet_dedup_key}`;
        records_conflict += 1;
      }
    }

    // Strip internal helper flags before saving
    const { _isKnownMarket, _isKnownCommodity, unit_raw, ...docToSave } = normalized;
    void _isKnownMarket;
    void _isKnownCommodity;
    void unit_raw;

    try {
      await MandiPrice.create(docToSave);
      records_inserted += 1;
    } catch (err) {
      if (err.code === 11000) {
        records_duplicate += 1;
      } else {
        records_rejected += 1;
        if (rejected_samples.length < 25) {
          rejected_samples.push({ reason: err.message, raw });
        }
      }
    }
  }

  const status = fetchError
    ? rawRecords.length > 0
      ? 'partial'
      : 'failed'
    : 'success';

  const auditLog = await DataAuditLog.create({
    run_id,
    source,
    operation,
    started_at,
    finished_at: new Date(),
    status,
    records_retrieved: rawRecords.length,
    records_inserted,
    records_duplicate,
    records_rejected,
    records_conflict,
    latest_observation_date,
    error_message: fetchError,
    rejected_samples,
  });

  return auditLog.toObject();
}

/**
 * Ingests arrival/quantity records into mandi_arrivals.
 */
export async function ingestArrivalRecords(
  rawRecords,
  { source, ingestion_method, operation = 'sync_quantities', fetchError = null }
) {
  const run_id = crypto.randomUUID();
  const started_at = new Date();

  let records_inserted = 0;
  let records_duplicate = 0;
  let records_rejected = 0;
  let latest_observation_date = null;
  const rejected_samples = [];

  for (const raw of rawRecords) {
    const rawMarket = raw.market ?? raw.market_name ?? raw.apmc ?? '';
    const rawCommodity = raw.commodity ?? raw.commodity_name ?? '';
    const marketMatch =
      resolveMarket(rawMarket) ||
      (raw.market_id !== undefined ? resolveMarketByCedaId(raw.market_id) : null);
    const commodityMatch =
      resolveCommodity(rawCommodity) ||
      (raw.commodity_id !== undefined ? resolveCommodityByCedaId(raw.commodity_id) : null);

    const arrivalDate = normalizeDate(raw.arrival_date ?? raw.date);
    const qty = toNumber(raw.arrival_quantity ?? raw.quantity ?? raw.arrivals);
    const unit = raw.unit || 'tonnes';

    if (!marketMatch || !commodityMatch || !arrivalDate || !Number.isFinite(qty) || qty < 0) {
      records_rejected += 1;
      if (rejected_samples.length < 25) {
        rejected_samples.push({ reason: 'Invalid or unmapped arrival record', raw });
      }
      continue;
    }

    if (!latest_observation_date || arrivalDate > latest_observation_date) {
      latest_observation_date = arrivalDate;
    }

    try {
      await MandiArrival.create({
        state: marketMatch.state,
        district: marketMatch.district,
        market: marketMatch.canonical_name,
        market_id: marketMatch.canonical_id,
        market_raw: String(rawMarket).trim(),
        commodity: commodityMatch.canonical_name,
        commodity_raw: String(rawCommodity).trim(),
        variety: raw.variety || 'All',
        arrival_quantity: qty,
        unit,
        arrival_date: arrivalDate,
        fetched_at: started_at,
        source,
        ingestion_method,
        raw_payload: raw,
      });
      records_inserted += 1;
    } catch (err) {
      if (err.code === 11000) {
        records_duplicate += 1;
      } else {
        records_rejected += 1;
        if (rejected_samples.length < 25) {
          rejected_samples.push({ reason: err.message, raw });
        }
      }
    }
  }

  const auditLog = await DataAuditLog.create({
    run_id,
    source,
    operation,
    started_at,
    finished_at: new Date(),
    status: fetchError ? (rawRecords.length > 0 ? 'partial' : 'failed') : 'success',
    records_retrieved: rawRecords.length,
    records_inserted,
    records_duplicate,
    records_rejected,
    latest_observation_date,
    error_message: fetchError,
    rejected_samples,
  });

  return auditLog.toObject();
}
