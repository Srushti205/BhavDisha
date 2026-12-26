import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const CACHE_DIR = path.resolve(__dirname, '../../cache');
const RATE_LIMIT_FILE = path.join(CACHE_DIR, 'ceda_ratelimit.json');
const MAX_REQUESTS_PER_HOUR = 38; // Safe buffer under CEDA's 40 req/hr limit
const ONE_HOUR_MS = 60 * 60 * 1000;

function ensureCacheDir() {
  if (!fs.existsSync(CACHE_DIR)) {
    fs.mkdirSync(CACHE_DIR, { recursive: true });
  }
}

function loadRateHistory() {
  ensureCacheDir();
  try {
    if (fs.existsSync(RATE_LIMIT_FILE)) {
      const parsed = JSON.parse(fs.readFileSync(RATE_LIMIT_FILE, 'utf8'));
      const cutoff = Date.now() - ONE_HOUR_MS;
      return Array.isArray(parsed) ? parsed.filter((ts) => ts > cutoff) : [];
    }
  } catch {
    // ignore corrupt rate limit file
  }
  return [];
}

function recordRequestTimestamp() {
  const cutoff = Date.now() - ONE_HOUR_MS;
  const history = loadRateHistory().filter((ts) => ts > cutoff);
  history.push(Date.now());
  try {
    fs.writeFileSync(RATE_LIMIT_FILE, JSON.stringify(history));
  } catch {
    // ignore write error
  }
  return history.length;
}

export function getCedaRateLimitStatus() {
  const history = loadRateHistory();
  return {
    usedLastHour: history.length,
    maxPerHour: MAX_REQUESTS_PER_HOUR,
    remaining: Math.max(0, MAX_REQUESTS_PER_HOUR - history.length),
  };
}

function readCache(filename, ttlMs) {
  const filePath = path.join(CACHE_DIR, filename);
  if (!fs.existsSync(filePath)) return null;
  try {
    const stat = fs.statSync(filePath);
    if (ttlMs && Date.now() - stat.mtimeMs > ttlMs) return null;
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return null;
  }
}

function writeCache(filename, data) {
  ensureCacheDir();
  try {
    fs.writeFileSync(path.join(CACHE_DIR, filename), JSON.stringify(data, null, 2));
  } catch {
    // ignore cache write failure
  }
}

async function cedaFetch(endpoint, { method = 'GET', body = null, retries = 2 } = {}) {
  const token = process.env.CEDA_API_TOKEN;
  const baseUrl = (process.env.CEDA_API_BASE_URL || 'https://api.ceda.ashoka.edu.in/v1').replace(/\/$/, '');

  if (!token) {
    throw new Error('CEDA_API_TOKEN is not configured');
  }

  const rate = getCedaRateLimitStatus();
  if (rate.remaining <= 0) {
    const err = new Error('CEDA hourly rate limit reached (38/40 safety cap)');
    err.code = 'RATE_LIMITED';
    throw err;
  }

  let lastErr;
  for (let attempt = 0; attempt <= retries; attempt += 1) {
    recordRequestTimestamp();
    try {
      const res = await fetch(`${baseUrl}${endpoint}`, {
        method,
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
          ...(body ? { 'Content-Type': 'application/json' } : {}),
        },
        ...(body ? { body: JSON.stringify(body) } : {}),
        signal: AbortSignal.timeout(25000),
      });

      if (res.status === 401 || res.status === 403) {
        const err = new Error(`CEDA authentication failed (HTTP ${res.status})`);
        err.code = 'AUTH_ERROR';
        throw err;
      }
      if (res.status === 429) {
        const err = new Error('CEDA HTTP 429 Too Many Requests');
        err.code = 'RATE_LIMITED';
        throw err;
      }
      if (!res.ok) {
        throw new Error(`CEDA HTTP ${res.status} on ${endpoint}`);
      }

      const contentType = res.headers.get('content-type') || '';
      if (!contentType.includes('application/json')) {
        throw new Error(`CEDA returned non-JSON (${contentType}) on ${endpoint}`);
      }

      return await res.json();
    } catch (err) {
      lastErr = err;
      if (err.code === 'AUTH_ERROR' || err.code === 'RATE_LIMITED' || attempt === retries) {
        throw err;
      }
      await new Promise((r) => setTimeout(r, 1500 * (attempt + 1)));
    }
  }
  throw lastErr;
}

export async function getCedaCommodities({ forceRefresh = false } = {}) {
  const TTL_7D = 7 * 24 * 60 * 60 * 1000;
  if (!forceRefresh) {
    const cached = readCache('ceda_commodities.json', TTL_7D);
    if (cached) return cached;
  }
  const data = await cedaFetch('/agmarknet/commodities');
  writeCache('ceda_commodities.json', data);
  return data;
}

export async function getCedaGeographies({ forceRefresh = false } = {}) {
  const TTL_7D = 7 * 24 * 60 * 60 * 1000;
  if (!forceRefresh) {
    const cached = readCache('ceda_geographies.json', TTL_7D);
    if (cached) return cached;
  }
  const data = await cedaFetch('/agmarknet/geographies');
  writeCache('ceda_geographies.json', data);
  return data;
}

export async function fetchCedaPrices({
  commodity_id,
  state_id = 27,
  district_id = [516, 521],
  market_id = undefined,
  from_date,
  to_date,
  cacheTtlMs = 6 * 60 * 60 * 1000,
}) {
  const cacheKey = `ceda_prices_${commodity_id}_${state_id}_${district_id.join('-')}_${from_date}_${to_date}.json`;
  const cached = readCache(cacheKey, cacheTtlMs);
  if (cached) {
    return { records: cached.output?.data || [], fromCache: true, error: null };
  }

  const payload = { commodity_id, state_id, district_id, from_date, to_date };
  if (market_id && market_id.length > 0) payload.market_id = market_id;

  const data = await cedaFetch('/agmarknet/prices', { method: 'POST', body: payload });
  writeCache(cacheKey, data);
  return { records: data.output?.data || [], fromCache: false, error: null };
}

export async function fetchCedaQuantities({
  commodity_id,
  state_id = 27,
  district_id = [516, 521],
  market_id = undefined,
  from_date,
  to_date,
  cacheTtlMs = 6 * 60 * 60 * 1000,
}) {
  const cacheKey = `ceda_quantities_${commodity_id}_${state_id}_${district_id.join('-')}_${from_date}_${to_date}.json`;
  const cached = readCache(cacheKey, cacheTtlMs);
  if (cached) {
    return { records: cached.output?.data || [], fromCache: true, error: null };
  }

  const payload = { commodity_id, state_id, district_id, from_date, to_date };
  if (market_id && market_id.length > 0) payload.market_id = market_id;

  const data = await cedaFetch('/agmarknet/quantities', { method: 'POST', body: payload });
  writeCache(cacheKey, data);
  return { records: data.output?.data || [], fromCache: false, error: null };
}
