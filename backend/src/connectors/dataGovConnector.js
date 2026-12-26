/**
 * Connector for data.gov.in Agmarknet daily mandi prices API.
 * Credentials are read strictly from process.env and never logged or returned.
 */
export async function fetchDataGovPrices({
  state = 'Maharashtra',
  commodities = ['Onion', 'Tomato'],
  limit = 100,
} = {}) {
  const apiKey = process.env.DATA_GOV_API_KEY;
  const resourceId = process.env.DATA_GOV_RESOURCE_ID || '9ef84268-d588-465a-a308-a864a43d0070';

  if (!apiKey) {
    return { records: [], error: 'DATA_GOV_API_KEY is not configured' };
  }

  const allRecords = [];
  const errors = [];

  for (const commodity of commodities) {
    let offset = 0;
    let total = Infinity;

    try {
      while (offset < total) {
        const params = new URLSearchParams({
          'api-key': apiKey,
          format: 'json',
          limit: String(limit),
          offset: String(offset),
          'filters[state]': state,
          'filters[commodity]': commodity,
        });

        const url = `https://api.data.gov.in/resource/${resourceId}?${params.toString()}`;
        const res = await fetch(url, { signal: AbortSignal.timeout(20000) });

        if (!res.ok) {
          throw new Error(`HTTP ${res.status} for ${commodity}`);
        }

        const data = await res.json();
        if (data.status && data.status !== 'ok') {
          throw new Error(data.message || `API status ${data.status} for ${commodity}`);
        }

        const batch = Array.isArray(data.records) ? data.records : [];
        allRecords.push(...batch);

        total = Number(data.total ?? batch.length);
        if (batch.length < limit) break;
        offset += limit;
      }
    } catch (err) {
      errors.push(`${commodity}: ${err.message}`);
    }
  }

  return {
    records: allRecords,
    error: errors.length > 0 ? errors.join('; ') : null,
  };
}
