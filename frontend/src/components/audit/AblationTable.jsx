import { AUDIT_COPY } from './auditCopy'
import { BACKTEST_ROWS, BACKTEST_SUMMARY, ABLATION_INTEGRITY, EVIDENCE_PENDING_MARK } from './evidenceData'

function Cell({ value, prefix = '', suffix = '' }) {
  if (value === null || value === undefined) {
    return <span className="bd-pending-pill">{EVIDENCE_PENDING_MARK}</span>
  }
  return (
    <span className="bd-num">
      {prefix}
      {value}
      {suffix}
    </span>
  )
}

export default function AblationTable({ lang = 'en' }) {
  const c = AUDIT_COPY[lang] ?? AUDIT_COPY.en
  const strategies = BACKTEST_ROWS.filter((r) => r.kind === 'strategy')
  const ablations = BACKTEST_ROWS.filter((r) => r.kind === 'ablation')

  const renderRow = (row) => (
    <tr key={row.id} className={row.reference ? 'is-reference' : ''}>
      <td>
        <strong>{row.label}</strong>
        {row.reference ? <span className="bd-ref-flag">{c.reference}</span> : null}
      </td>
      <td>
        <Cell value={null} />
      </td>
      <td>
        {row.reference ? <span className="bd-num">₹0</span> : <Cell value={null} />}
      </td>
      <td>
        <Cell value={null} />
      </td>
      <td>{row.id === 'abl_abstention' ? <span className="bd-num">0%</span> : <Cell value={null} />}</td>
    </tr>
  )

  return (
    <section className="bd-audit-block" aria-label={c.ablationTitle}>
      <h2 className="bd-audit-h2">{c.ablationTitle}</h2>
      <p className="bd-audit-sub">{c.ablationSub}</p>

      <div className="bd-ablation-wrap">
        <table className="bd-ablation">
          <thead>
            <tr>
              <th>{c.colStrategy}</th>
              <th className="is-num">{c.colRegret}</th>
              <th className="is-num">{c.colSavings}</th>
              <th className="is-num">{c.colCoverage}</th>
              <th className="is-num">{c.colAbstention}</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map(renderRow)}
            <tr className="bd-ablation-divider">
              <td colSpan={5}>Rupee-Regret Ablations</td>
            </tr>
            {ablations.map(renderRow)}
          </tbody>
        </table>
      </div>

      <div className="bd-integrity-card">
        <h3>{c.integrityTitle}</h3>
        <p>
          <strong>{ABLATION_INTEGRITY.label}:</strong>{' '}
          <span className="bd-pending-pill">{EVIDENCE_PENDING_MARK}</span>
        </p>
        <p className="bd-audit-note">{ABLATION_INTEGRITY.note}</p>
      </div>

      <p className="bd-audit-note">{c.footnote}</p>
    </section>
  )
}
