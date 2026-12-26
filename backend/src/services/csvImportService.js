import crypto from 'crypto';
import { parse } from 'csv-parse/sync';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { CsvImportLog } from '../models/CsvImportLog.js';
import { ingestArrivalRecords, ingestPriceRecords } from './ingestionService.js';
import { normalizePriceRecord } from './normalizer.js';
import { validatePriceRecord } from './validator.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const UPLOADS_DIR = path.resolve(__dirname, '../../uploads');

const DEFAULT_HEADER_ALIASES = {
  market: ['market', 'market name', 'apmc', 'mandi', 'center', 'bajar samiti'],
  district: ['district', 'dist'],
  commodity: ['commodity', 'commodity name', 'crop', 'sheimal'],
  variety: ['variety', 'variety name', 'type', 'grade'],
  min_price: ['min_price', 'min price', 'min', 'min rate', 'minimum price', 'min. price'],
  max_price: ['max_price', 'max price', 'max', 'max rate', 'maximum price', 'max. price'],
  modal_price: ['modal_price', 'modal price', 'modal', 'modal rate', 'avg price', 'average'],
  price_date: ['price_date', 'arrival_date', 'arrival date', 'date', 'reported date'],
  unit: ['unit', 'price unit', 'rate unit'],
  arrival_quantity: ['arrival_quantity', 'arrivals', 'arrival', 'quantity', 'qty', 'inflow'],
};

export function detectColumnMapping(headers, customMapping = {}) {
  const lowerHeaders = headers.map((h) => ({ raw: h, norm: h.trim().toLowerCase() }));
  const mapping = {};

  for (const [targetField, aliases] of Object.entries(DEFAULT_HEADER_ALIASES)) {
    if (customMapping[targetField] && headers.includes(customMapping[targetField])) {
      mapping[targetField] = customMapping[targetField];
      continue;
    }
    const found = lowerHeaders.find((h) => aliases.includes(h.norm));
    if (found) mapping[targetField] = found.raw;
  }
  return mapping;
}

function mapCsvRow(row, mapping) {
  const mapped = {};
  for (const [targetField, sourceCol] of Object.entries(mapping)) {
    if (sourceCol && row[sourceCol] !== undefined) {
      mapped[targetField] = row[sourceCol];
    }
  }
  // MSAMB Maharashtra rates are in Rs/Quintal when unit column is omitted
  if (!mapped.unit) {
    mapped.unit = 'INR/quintal';
  }
  mapped.state = mapped.state || 'Maharashtra';
  return mapped;
}

export function previewMsambCsv(buffer, customMapping = {}) {
  const records = parse(buffer, {
    columns: true,
    skip_empty_lines: true,
    trim: true,
    bom: true,
  });

  const headers = records.length > 0 ? Object.keys(records[0]) : [];
  const detectedMapping = detectColumnMapping(headers, customMapping);

  let validCount = 0;
  let invalidCount = 0;
  const previewRows = [];

  records.forEach((rawRow, idx) => {
    const mapped = mapCsvRow(rawRow, detectedMapping);
    const normalized = normalizePriceRecord(mapped, {
      source: 'MSAMB',
      ingestion_method: 'CSV',
    });
    const validation = validatePriceRecord(normalized, { requireKnownMaster: true });
    if (validation.valid) validCount += 1;
    else invalidCount += 1;

    if (idx < 25) {
      previewRows.push({
        rowNumber: idx + 1,
        market: normalized.market,
        commodity: normalized.commodity,
        variety: normalized.variety,
        min_price: normalized.min_price,
        max_price: normalized.max_price,
        modal_price: normalized.modal_price,
        price_date: normalized.price_date,
        valid: validation.valid,
        errors: validation.errors,
      });
    }
  });

  return {
    headers,
    detectedMapping,
    totalRows: records.length,
    validCount,
    invalidCount,
    previewRows,
  };
}

export async function importMsambCsv(buffer, originalFilename, customMapping = {}) {
  if (!fs.existsSync(UPLOADS_DIR)) {
    fs.mkdirSync(UPLOADS_DIR, { recursive: true });
  }

  const import_id = crypto.randomUUID();
  const safeName = path.basename(originalFilename).replace(/[^a-zA-Z0-9._-]/g, '_');
  const archived_path = path.join(UPLOADS_DIR, `msamb_${Date.now()}_${safeName}`);
  fs.writeFileSync(archived_path, buffer);

  const records = parse(buffer, {
    columns: true,
    skip_empty_lines: true,
    trim: true,
    bom: true,
  });

  const headers = records.length > 0 ? Object.keys(records[0]) : [];
  const column_mapping = detectColumnMapping(headers, customMapping);
  const mappedRows = records.map((row) => mapCsvRow(row, column_mapping));

  const priceAudit = await ingestPriceRecords(mappedRows, {
    source: 'MSAMB',
    ingestion_method: 'CSV',
    operation: 'csv_import',
    requireKnownMaster: true,
  });

  // Also ingest arrivals if arrival_quantity column was mapped
  let arrivalAudit = null;
  if (column_mapping.arrival_quantity) {
    const arrivalRows = mappedRows
      .filter((r) => r.arrival_quantity !== undefined && r.arrival_quantity !== '')
      .map((r) => ({
        ...r,
        arrival_date: r.price_date,
        unit: 'quintals',
      }));
    if (arrivalRows.length > 0) {
      arrivalAudit = await ingestArrivalRecords(arrivalRows, {
        source: 'MSAMB',
        ingestion_method: 'CSV',
        operation: 'csv_import_arrivals',
      });
    }
  }

  const error_rows = (priceAudit.rejected_samples || []).map((s) => ({
    row_number: s.row_number ?? null,
    reason: s.reason,
    raw: s.raw,
  }));

  const status =
    priceAudit.records_rejected > 0 && priceAudit.records_inserted === 0
      ? 'failed'
      : priceAudit.records_rejected > 0
      ? 'completed_with_errors'
      : 'completed';

  const importLog = await CsvImportLog.create({
    import_id,
    original_filename: originalFilename,
    archived_path,
    uploaded_at: new Date(),
    column_mapping,
    total_rows: records.length,
    accepted_count: priceAudit.records_inserted,
    duplicate_count: priceAudit.records_duplicate,
    rejected_count: priceAudit.records_rejected,
    conflict_count: priceAudit.records_conflict,
    error_rows,
    status,
  });

  return {
    importLog: importLog.toObject(),
    priceAudit,
    arrivalAudit,
  };
}
