import { CommodityMaster } from '../models/CommodityMaster.js';
import { MandiMaster } from '../models/MandiMaster.js';
import { VarietyAlias } from '../models/VarietyAlias.js';

const SEED_MANDIS = [
  {
    canonical_id: 'lasalgaon',
    canonical_name: 'Lasalgaon',
    state: 'Maharashtra',
    district: 'Nashik',
    ceda_state_id: 27,
    ceda_district_id: 516,
    ceda_market_ids: [],
    aliases: ['lasalgaon', 'apmc lasalgaon'],
    distance_km: 56,
    is_target_market: true,
  },
  {
    canonical_id: 'pimpalgaon',
    canonical_name: 'Pimpalgaon Baswant',
    state: 'Maharashtra',
    district: 'Nashik',
    ceda_state_id: 27,
    ceda_district_id: 516,
    ceda_market_ids: [],
    aliases: ['pimpalgaon baswant', 'apmc pimpalgaon baswant', 'pimpalgaon', 'pimpalgaon(b)'],
    distance_km: 23,
    is_target_market: true,
  },
  {
    canonical_id: 'yeola',
    canonical_name: 'Yeola',
    state: 'Maharashtra',
    district: 'Nashik',
    ceda_state_id: 27,
    ceda_district_id: 516,
    ceda_market_ids: [],
    aliases: ['yeola', 'apmc yeola'],
    distance_km: 89,
    is_target_market: true,
  },
  {
    canonical_id: 'pune',
    canonical_name: 'Pune (Gultekdi)',
    state: 'Maharashtra',
    district: 'Pune',
    ceda_state_id: 27,
    ceda_district_id: 521,
    ceda_market_ids: [],
    aliases: ['pune', 'apmc pune', 'pune (gultekdi)', 'pune(gultekdi)', 'gultekdi'],
    distance_km: 210,
    is_target_market: true,
  },
];

const SEED_COMMODITIES = [
  {
    canonical_name: 'Onion',
    ceda_commodity_id: 23,
    aliases: ['onion', 'kanda', 'pyaz', 'red onion'],
    is_target_commodity: true,
  },
  {
    canonical_name: 'Tomato',
    ceda_commodity_id: 78,
    aliases: ['tomato', 'tamatar'],
    is_target_commodity: true,
  },
];

const SEED_VARIETIES = [
  {
    commodity: 'Onion',
    canonical_variety: 'Red',
    aliases: ['red', 'red onion', 'nasik red', 'lal', 'nashik red'],
    compatible_with: ['Red'],
  },
  {
    commodity: 'Onion',
    canonical_variety: 'Local',
    aliases: ['local', 'gavran'],
    compatible_with: ['Local'],
  },
  {
    commodity: 'Onion',
    canonical_variety: 'Pole',
    aliases: ['pole'],
    compatible_with: ['Pole'],
  },
  {
    commodity: 'Onion',
    canonical_variety: 'Other',
    aliases: ['other', 'unclassified', 'f.a.q.', 'faq'],
    compatible_with: ['Other'],
  },
  {
    commodity: 'Tomato',
    canonical_variety: 'Local',
    aliases: ['local', 'desi'],
    compatible_with: ['Local'],
  },
  {
    commodity: 'Tomato',
    canonical_variety: 'Hybrid',
    aliases: ['hybrid', 'vaishali'],
    compatible_with: ['Hybrid'],
  },
  {
    commodity: 'Tomato',
    canonical_variety: 'Other',
    aliases: ['other', 'f.a.q.', 'faq'],
    compatible_with: ['Other', 'Local', 'Hybrid'],
  },
];

let cache = {
  mandis: [],
  commodities: [],
  varieties: [],
};

export function cleanName(value) {
  return String(value ?? '')
    .trim()
    .replace(/\s+/g, ' ')
    .toLowerCase();
}

export async function seedMasterData() {
  for (const m of SEED_MANDIS) {
    await MandiMaster.updateOne(
      { canonical_id: m.canonical_id },
      { $setOnInsert: m },
      { upsert: true }
    );
  }
  for (const c of SEED_COMMODITIES) {
    await CommodityMaster.updateOne(
      { canonical_name: c.canonical_name },
      { $setOnInsert: c },
      { upsert: true }
    );
  }
  for (const v of SEED_VARIETIES) {
    await VarietyAlias.updateOne(
      { commodity: v.commodity, canonical_variety: v.canonical_variety },
      { $setOnInsert: v },
      { upsert: true }
    );
  }
  await refreshMasterCache();
}

export async function refreshMasterCache() {
  const [mandis, commodities, varieties] = await Promise.all([
    MandiMaster.find({}).lean(),
    CommodityMaster.find({}).lean(),
    VarietyAlias.find({}).lean(),
  ]);
  cache = { mandis, commodities, varieties };
  return cache;
}

export function resolveMarket(rawMarket) {
  const key = cleanName(rawMarket);
  if (!key) return null;
  return (
    cache.mandis.find(
      (m) =>
        cleanName(m.canonical_name) === key ||
        m.canonical_id === key ||
        (m.aliases || []).some((a) => cleanName(a) === key)
    ) || null
  );
}

export function resolveMarketByCedaId(cedaMarketId) {
  const id = Number(cedaMarketId);
  if (!Number.isFinite(id)) return null;
  return cache.mandis.find((m) => (m.ceda_market_ids || []).includes(id)) || null;
}

export function resolveCommodityByCedaId(cedaCommodityId) {
  const id = Number(cedaCommodityId);
  if (!Number.isFinite(id)) return null;
  return cache.commodities.find((c) => c.ceda_commodity_id === id) || null;
}

export function resolveCommodity(rawCommodity) {
  const key = cleanName(rawCommodity);
  if (!key) return null;
  return (
    cache.commodities.find(
      (c) =>
        cleanName(c.canonical_name) === key ||
        (c.aliases || []).some((a) => cleanName(a) === key)
    ) || null
  );
}

export function resolveVariety(commodity, rawVariety) {
  const key = cleanName(rawVariety);
  if (!key) return 'Other';
  const match = cache.varieties.find(
    (v) =>
      v.commodity === commodity &&
      (cleanName(v.canonical_variety) === key ||
        (v.aliases || []).some((a) => cleanName(a) === key))
  );
  return match ? match.canonical_variety : String(rawVariety).trim();
}

export function getMasterSnapshot() {
  return cache;
}
