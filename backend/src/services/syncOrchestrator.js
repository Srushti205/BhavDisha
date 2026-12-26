import cron from 'node-cron';
import {
  fetchCedaPrices,
  fetchCedaQuantities,
  getCedaCommodities,
  getCedaGeographies,
} from '../connectors/cedaConnector.js';
import { fetchDataGovPrices } from '../connectors/dataGovConnector.js';
import { DataAuditLog } from '../models/DataAuditLog.js';
import { ingestArrivalRecords, ingestPriceRecords } from './ingestionService.js';

let cronTask = null;
let isSyncRunning = false;

function formatYMD(date) {
  return date.toISOString().slice(0, 10);
}

/**
 * Runs unified ingestion across data.gov.in and CEDA.
 * Failures in one source never block the other source.
 */
export async function runFullSync({ lookbackDays = 30 } = {}) {
  if (isSyncRunning) {
    return { skipped: true, reason: 'Sync already in progress' };
  }
  isSyncRunning = true;
  const results = {};

  try {
    // 1. data.gov.in daily prices
    const dgRes = await fetchDataGovPrices({
      state: 'Maharashtra',
      commodities: ['Onion', 'Tomato'],
    });
    results.dataGov = await ingestPriceRecords(dgRes.records, {
      source: 'data.gov.in',
      ingestion_method: 'API',
      operation: 'sync_prices',
      requireKnownMaster: true,
      fetchError: dgRes.error,
    });

    // 2. CEDA master data (cached 7d) + prices & quantities (within 38/40 hr cap)
    try {
      await Promise.all([getCedaCommodities(), getCedaGeographies()]);

      const toDate = new Date();
      const fromDate = new Date(toDate.getTime() - lookbackDays * 24 * 60 * 60 * 1000);
      const from_date = formatYMD(fromDate);
      const to_date = formatYMD(toDate);

      const cedaPriceRecords = [];
      const cedaQtyRecords = [];
      const cedaErrors = [];

      // Onion (23) & Tomato (78) for Nashik (516) and Pune (521)
      for (const commodity_id of [23, 78]) {
        try {
          const pRes = await fetchCedaPrices({
            commodity_id,
            state_id: 27,
            district_id: [516, 521],
            from_date,
            to_date,
          });
          cedaPriceRecords.push(
            ...pRes.records.map((r) => ({
              ...r,
              commodity: commodity_id === 23 ? 'Onion' : 'Tomato',
            }))
          );
        } catch (err) {
          cedaErrors.push(`prices(${commodity_id}): ${err.message}`);
        }

        try {
          const qRes = await fetchCedaQuantities({
            commodity_id,
            state_id: 27,
            district_id: [516, 521],
            from_date,
            to_date,
          });
          cedaQtyRecords.push(
            ...qRes.records.map((r) => ({
              ...r,
              commodity: commodity_id === 23 ? 'Onion' : 'Tomato',
            }))
          );
        } catch (err) {
          cedaErrors.push(`quantities(${commodity_id}): ${err.message}`);
        }
      }

      results.cedaPrices = await ingestPriceRecords(cedaPriceRecords, {
        source: 'CEDA',
        ingestion_method: 'API',
        operation: 'sync_prices',
        requireKnownMaster: true,
        fetchError: cedaErrors.length > 0 ? cedaErrors.join('; ') : null,
      });

      results.cedaQuantities = await ingestArrivalRecords(cedaQtyRecords, {
        source: 'CEDA',
        ingestion_method: 'API',
        operation: 'sync_quantities',
        fetchError: cedaErrors.length > 0 ? cedaErrors.join('; ') : null,
      });
    } catch (err) {
      results.cedaError = err.message;
      await DataAuditLog.create({
        run_id: `ceda-err-${Date.now()}`,
        source: 'CEDA',
        operation: 'sync_prices',
        started_at: new Date(),
        finished_at: new Date(),
        status: err.code === 'RATE_LIMITED' ? 'rate_limited' : 'failed',
        error_message: err.message,
      });
    }

    return results;
  } finally {
    isSyncRunning = false;
  }
}

export function startScheduler() {
  const schedule = process.env.SYNC_CRON_SCHEDULE || '0 */6 * * *';
  if (!cron.validate(schedule)) {
    console.warn(`Invalid SYNC_CRON_SCHEDULE "${schedule}", scheduler disabled.`);
    return null;
  }
  if (cronTask) cronTask.stop();
  cronTask = cron.schedule(schedule, () => {
    console.log(`[Scheduler] Running scheduled mandi sync at ${new Date().toISOString()}`);
    runFullSync().catch((err) => console.error('[Scheduler] Sync error:', err));
  });
  console.log(`Ingestion scheduler active (${schedule})`);
  return cronTask;
}

export function stopScheduler() {
  if (cronTask) {
    cronTask.stop();
    cronTask = null;
  }
}
