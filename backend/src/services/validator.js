/**
 * Common validation layer for standardised mandi price records.
 * Checks mandatory fields, dates, price consistency, units, and master mappings.
 */
export function validatePriceRecord(record, { requireKnownMaster = true } = {}) {
  const errors = [];

  // 1. Missing mandatory fields
  if (!record.market) errors.push('Missing market');
  if (!record.commodity) errors.push('Missing commodity');
  if (!record.price_date) errors.push('Missing or invalid price_date');
  if (
    !Number.isFinite(record.min_price) ||
    !Number.isFinite(record.max_price) ||
    !Number.isFinite(record.modal_price)
  ) {
    errors.push('Missing or non-numeric price fields');
  }

  // 2. Future observation date check
  if (record.price_date) {
    const todayYMD = new Date().toISOString().slice(0, 10);
    if (record.price_date > todayYMD) {
      errors.push(`Future observation date: ${record.price_date}`);
    }
  }

  // 3-5. Price bounds and positivity
  if (
    Number.isFinite(record.min_price) &&
    Number.isFinite(record.max_price) &&
    Number.isFinite(record.modal_price)
  ) {
    if (record.min_price <= 0 || record.max_price <= 0 || record.modal_price <= 0) {
      errors.push('Prices must be positive (> 0)');
    }
    if (record.min_price > record.max_price) {
      errors.push(`min_price (${record.min_price}) > max_price (${record.max_price})`);
    }
    if (record.modal_price < record.min_price || record.modal_price > record.max_price) {
      errors.push(
        `modal_price (${record.modal_price}) outside [${record.min_price}, ${record.max_price}]`
      );
    }
  }

  // 6. Unknown market / commodity mapping
  if (requireKnownMaster) {
    if (!record._isKnownMarket) {
      errors.push(`Unknown market mapping: "${record.market_raw || record.market}"`);
    }
    if (!record._isKnownCommodity) {
      errors.push(`Unknown commodity mapping: "${record.commodity_raw || record.commodity}"`);
    }
  }

  // 8. Unit verification (never silently convert unknown units)
  if (record.unit !== 'INR/quintal') {
    errors.push(`Unconfirmed or unsupported price unit: "${record.unit_raw || 'missing'}"`);
  }

  // 9. Sanity check for suspected ₹/kg misreported as ₹/quintal (e.g. Pune 'Other' at ₹4–₹15)
  if (
    Number.isFinite(record.modal_price) &&
    (record.commodity === 'Onion' || record.commodity === 'Tomato') &&
    record.modal_price < 50
  ) {
    errors.push(
      `Suspect unit mismatch: modal_price (${record.modal_price}) is below ₹50/quintal threshold`
    );
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}
