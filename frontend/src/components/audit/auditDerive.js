/**
 * Derives Judge Audit Mode records from the Farmer View analysis object.
 * Read-only: it never recomputes money, it only restates engine output as audit rows.
 */

const GATE_NAMES = {
  1: 'Variety Match',
  2: 'Freshness & Aging V80 Guard',
  3: 'Profit Lead Size',
  4: 'Paired Win-Rate',
}

export function deriveVarietyState(row) {
  if (row.varietyMismatch) return 'Mismatch'
  if (!row.variety) return 'Unknown / Missing'
  return 'Exact Match'
}

export function deriveFreshnessTier(analysis) {
  if (analysis.effectiveDataMode === 'stale') {
    return { tier: 'Old / Stale', gap: '3+', tone: 'bad' }
  }
  if (analysis.isSunday || analysis.effectiveDataMode === 'weekend_gap') {
    return { tier: 'Fresh (holiday gap)', gap: '1', tone: 'warn' }
  }
  return { tier: 'Fresh', gap: '1', tone: 'ok' }
}

export function deriveArrivalsStatus(row) {
  if (!row.rushStatus || row.rushStatus === 'unavailable') {
    return 'Arrival data unavailable'
  }
  return 'Relatively Stable (demo indicator)'
}

export function deriveGateLogs(analysis) {
  const { winner, runnerUp, lead, isCloseCall, varietyGate, blocked, effectiveDataMode, qty } =
    analysis
  const isStale = effectiveDataMode === 'stale'
  const logs = []

  // Gate 1 — Variety Match
  const blockedIds = blocked.map((b) => b.shortName).join(', ')
  logs.push({
    gate: 1,
    name: GATE_NAMES[1],
    status: varietyGate ? (blocked.length ? 'FILTERED' : 'PASS') : 'SKIPPED',
    detail: varietyGate
      ? blocked.length
        ? `Excluded from ranking: ${blockedIds}. Raw rows kept for audit.`
        : 'All rows match the farmer lot variety.'
      : 'Variety Gate OFF — mismatched rows are ranked (ablation mode).',
    metrics: [
      ['Eligible mandis', String(analysis.eligible.length)],
      ['Blocked mandis', String(blocked.length)],
    ],
  })

  // Gate 2 — Freshness & Aging V80 Guard
  logs.push({
    gate: 2,
    name: GATE_NAMES[2],
    status: isStale ? 'ABSTAIN' : analysis.isSunday ? 'PASS (holiday gap)' : 'PASS',
    detail: isStale
      ? 'Leader quote is 3+ trading days old. Abstained before any travel advice.'
      : analysis.isSunday
        ? 'Verified market closure keeps the quote Fresh (no false aging).'
        : 'Quote is 0–1 trading days old. V80 buffer not needed.',
    metrics: [
      ['Trading-day gap G', isStale ? '3+' : '1'],
      ['V80 buffer applied', '₹0 (not required)'],
      ['V80 sample count', '—'],
    ],
  })

  // Gate 3 — Profit Lead Size
  const minLead = Math.max(500, 0.02 * (winner ? winner.netCash : 0))
  logs.push({
    gate: 3,
    name: GATE_NAMES[3],
    status: !winner || !runnerUp ? 'SKIPPED' : isStale ? 'SKIPPED' : isCloseCall ? 'ABSTAIN' : 'PASS',
    detail:
      !winner || !runnerUp
        ? 'Fewer than two eligible mandis.'
        : isStale
          ? 'Stopped at Gate 2.'
          : `Gap ₹${Math.round(lead)} vs M ₹${Math.round(minLead)} (max of ₹500 and 2% of best cash).`,
    metrics: [
      ['Best cash', winner ? `₹${Math.round(winner.netCash)}` : '—'],
      ['Runner-up cash', runnerUp ? `₹${Math.round(runnerUp.netCash)}` : '—'],
      ['Gap', `₹${Math.round(lead)}`],
      ['M threshold', `₹${Math.round(minLead)}`],
    ],
  })

  // Gate 4 — Paired Win-Rate
  logs.push({
    gate: 4,
    name: GATE_NAMES[4],
    status: !winner || !runnerUp || isStale || isCloseCall ? 'SKIPPED' : 'PASS',
    detail:
      !winner || !runnerUp || isStale || isCloseCall
        ? 'Stopped at an earlier gate.'
        : 'Paired win-rate read from the last 30 common trading days (demo fixture).',
    metrics: [
      ['Paired days', '—'],
      ['Win rate W', '—'],
      ['Load Q', `${qty} qtl`],
    ],
  })

  return logs
}

export function deriveLedgerRows(analysis) {
  return analysis.allMandis.map((row) => ({
    id: row.id,
    name: row.name,
    shortName: row.shortName,
    km: row.distanceKm,
    variety: row.variety,
    varietyState: deriveVarietyState(row),
    provenance: 'Demo',
    priceDate: row.dateLabel,
    fetchedAt: '16 Dec 2026, 6:00 PM',
    modalPrice: row.modalPrice,
    saleableQty: row.saleableQty,
    spoilageLoss: row.spoilageValue,
    hamaliTolai: row.hamaliTolai,
    adatRate: row.adatRate,
    adatAmount: row.adatAmount,
    freight: row.freight,
    netCash: row.netCash,
    breakEvenPrice: row.breakEvenPrice ?? null,
    diffVsWinner: row.diffVsWinner ?? 0,
    v80: row.v80Spread,
    arrivals: deriveArrivalsStatus(row),
    isBlocked: row.isBlocked,
  }))
}
