/**
 * Evidence View data contract (Member 4).
 *
 * IMPORTANT: Every measured number below is left as null ("Pending") on purpose.
 * The report requires these values to come from generated artifacts
 * (backtest_results.json, data_audit.csv, pytest summary). Until those files
 * are generated, the UI must not show invented numbers.
 */

export const EVIDENCE_PENDING_MARK = 'Pending run'

export const BACKTEST_ROWS = [
  { id: 'baseline_a', label: 'Baseline A — Always Nearest (Pimpalgaon Baswant)', kind: 'strategy' },
  { id: 'baseline_b', label: 'Baseline B — Always Highest Modal', kind: 'strategy' },
  { id: 'baseline_c', label: 'Baseline C — Net-Cash Only (ungated)', kind: 'strategy' },
  { id: 'full', label: 'Full BhavDisha (Reference)', kind: 'strategy', reference: true },
  { id: 'abl_freshness', label: 'Ablation — Freshness & V80 OFF', kind: 'ablation' },
  { id: 'abl_abstention', label: 'Ablation — Abstention OFF (Gates 3 & 4 OFF)', kind: 'ablation' },
  { id: 'abl_per_quintal', label: 'Ablation — Per-Quintal Freight Mode', kind: 'ablation' },
]

export const BACKTEST_SUMMARY = {
  evaluatedDays: null, // N from backtest_results.json
  windowStart: null,
  windowEnd: null,
  avgRegretRs: null,
  coveragePct: null,
  abstentionPct: null,
  varietyFlipsCount: null,
  varietyFlipsPct: null,
  pytest: null, // "passed/total" from pytest summary
  source: 'backtest_results.json',
}

export const DATA_AUDIT_ROWS = [
  { id: 'range', label: 'Snapshot date range', value: null },
  { id: 'rows', label: 'Rows downloaded', value: null },
  { id: 'valid', label: 'Valid rows', value: null },
  { id: 'dupes', label: 'Duplicate rows', value: null },
  { id: 'invalid', label: 'Invalid price rows (min ≤ modal ≤ max violated)', value: null },
  { id: 'unmatched', label: 'Unmatched varieties', value: null },
  { id: 'missing', label: 'Missing dates (reporting gaps)', value: null },
]

export const ABLATION_INTEGRITY = {
  label: 'Mismatched-Variety Recommendation Flips (Variety Gate OFF)',
  count: null,
  pct: null,
  note:
    'Reported as recommendation flips, not rupees. A Red onion lot cannot earn a Pune Local onion price.',
}
