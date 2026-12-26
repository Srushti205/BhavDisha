import express from 'express';
import multer from 'multer';
import { MandiArrival } from '../models/MandiArrival.js';
import { MandiPrice } from '../models/MandiPrice.js';
import { importMsambCsv, previewMsambCsv } from '../services/csvImportService.js';
import { getMasterSnapshot } from '../services/masterData.js';
import {
  DEFAULT_SOURCE_PRIORITY,
  getDecisionEngineRates,
  getIngestionStatus,
} from '../services/queryService.js';
import { runFullSync } from '../services/syncOrchestrator.js';

const router = express.Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 10 * 1024 * 1024 }, // 10 MB
});

router.get('/mandi/rates', async (req, res) => {
  try {
    const { commodity = 'Onion', variety = null, priority } = req.query;
    const sourcePriority = priority
      ? String(priority)
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean)
      : DEFAULT_SOURCE_PRIORITY;

    const data = await getDecisionEngineRates({
      commodity: String(commodity),
      variety: variety ? String(variety) : null,
      sourcePriority,
    });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/mandi/history', async (req, res) => {
  try {
    const { market, commodity = 'Onion', from_date, to_date, limit = 180 } = req.query;
    const priceQuery = { commodity: String(commodity), data_status: { $ne: 'rejected' } };
    const arrivalQuery = { commodity: String(commodity) };

    if (market) {
      priceQuery.market = String(market);
      arrivalQuery.market = String(market);
    }
    if (from_date || to_date) {
      priceQuery.price_date = {};
      arrivalQuery.arrival_date = {};
      if (from_date) {
        priceQuery.price_date.$gte = String(from_date);
        arrivalQuery.arrival_date.$gte = String(from_date);
      }
      if (to_date) {
        priceQuery.price_date.$lte = String(to_date);
        arrivalQuery.arrival_date.$lte = String(to_date);
      }
    }

    const cap = Math.min(500, Math.max(1, Number(limit) || 180));
    const [prices, arrivals] = await Promise.all([
      MandiPrice.find(priceQuery).sort({ price_date: -1 }).limit(cap).select('-raw_payload').lean(),
      MandiArrival.find(arrivalQuery).sort({ arrival_date: -1 }).limit(cap).select('-raw_payload').lean(),
    ]);

    res.json({ prices, arrivals });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/master', (req, res) => {
  res.json(getMasterSnapshot());
});

router.get('/ingestion/status', async (req, res) => {
  try {
    const status = await getIngestionStatus();
    res.json(status);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/ingestion/sync', async (req, res) => {
  try {
    const lookbackDays = Number(req.body?.lookbackDays) || 30;
    const result = await runFullSync({ lookbackDays });
    res.json({ status: 'ok', result });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/ingestion/csv/preview', upload.single('file'), (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: 'CSV file is required (field name: file)' });
    }
    const customMapping = req.body?.mapping ? JSON.parse(req.body.mapping) : {};
    const preview = previewMsambCsv(req.file.buffer, customMapping);
    res.json(preview);
  } catch (err) {
    res.status(400).json({ error: err.message });
  }
});

router.post('/ingestion/csv/import', upload.single('file'), async (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: 'CSV file is required (field name: file)' });
    }
    const customMapping = req.body?.mapping ? JSON.parse(req.body.mapping) : {};
    const result = await importMsambCsv(
      req.file.buffer,
      req.file.originalname,
      customMapping
    );
    res.json(result);
  } catch (err) {
    res.status(400).json({ error: err.message });
  }
});

export default router;
