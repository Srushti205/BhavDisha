import { AUDIT_COPY } from './auditCopy'
import { DATA_AUDIT_ROWS, BACKTEST_SUMMARY, EVIDENCE_PENDING_MARK } from './evidenceData'

export default function DataAuditPanel({ lang = 'en' }) {
  const c = AUDIT_COPY[lang] ?? AUDIT_COPY.en

  return (
    <section className="bd-audit-block" aria-label={c.auditTitle}>
      <h2 className="bd-audit-h2">{c.auditTitle}</h2>
      <p className="bd-audit-sub">{c.auditSub}</p>

      <div className="bd-dataaudit-grid">
        {DATA_AUDIT_ROWS.map((row) => (
          <div key={row.id} className="bd-dataaudit-cell">
            <span className="bd-dataaudit-label">{row.label}</span>
            <span className="bd-dataaudit-value bd-num">
              {row.value ?? EVIDENCE_PENDING_MARK}
            </span>
          </div>
        ))}
        <div className="bd-dataaudit-cell">
          <span className="bd-dataaudit-label">{c.pytestLabel}</span>
          <span className="bd-dataaudit-value bd-num">
            {BACKTEST_SUMMARY.pytest ?? EVIDENCE_PENDING_MARK}
          </span>
        </div>
      </div>

      <p className="bd-audit-note">{c.pendingHint}</p>
    </section>
  )
}
