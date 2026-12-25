import { formatINR } from '../farmer/tempMock'
import { AUDIT_COPY } from './auditCopy'
import { deriveGateLogs, deriveLedgerRows } from './auditDerive'

const STATUS_TONE = {
  PASS: 'ok',
  'PASS (holiday gap)': 'ok',
  FILTERED: 'warn',
  SKIPPED: 'muted',
  ABSTAIN: 'bad',
}

export default function AuditLedger({ analysis, lang = 'en' }) {
  const c = AUDIT_COPY[lang] ?? AUDIT_COPY.en
  const logs = deriveGateLogs(analysis)
  const rows = deriveLedgerRows(analysis)

  return (
    <section className="bd-audit-block" aria-label={c.ledgerTitle}>
      <h2 className="bd-audit-h2">{c.ledgerTitle}</h2>
      <p className="bd-audit-sub">{c.ledgerSub}</p>

      <div className="bd-gate-grid">
        {logs.map((log) => (
          <article key={log.gate} className={`bd-gate-card is-${STATUS_TONE[log.status] ?? 'muted'}`}>
            <header className="bd-gate-head">
              <span className="bd-gate-num">Gate {log.gate}</span>
              <span className={`bd-gate-status is-${STATUS_TONE[log.status] ?? 'muted'}`}>
                {log.status}
              </span>
            </header>
            <h3 className="bd-gate-name">{log.name}</h3>
            <p className="bd-gate-detail">{log.detail}</p>
            <dl className="bd-gate-metrics">
              {log.metrics.map(([label, value]) => (
                <div key={label} className="bd-gate-metric">
                  <dt>{label}</dt>
                  <dd className="bd-num">{value}</dd>
                </div>
              ))}
            </dl>
          </article>
        ))}
      </div>

      <h2 className="bd-audit-h2" style={{ marginTop: 26 }}>
        {c.cashTitle}
      </h2>
      <p className="bd-audit-sub">{c.cashSub}</p>

      <div className="bd-ledger-wrap">
        <table className="bd-ledger">
          <thead>
            <tr>
              <th>{c.colMandi}</th>
              <th>{c.colKm}</th>
              <th>{c.colVariety}</th>
              <th>{c.colProvenance}</th>
              <th>{c.colPriceDate}</th>
              <th>{c.colFetchedAt}</th>
              <th className="is-num">{c.colModal}</th>
              <th className="is-num">{c.colSaleable}</th>
              <th className="is-num">{c.colSpoilage}</th>
              <th className="is-num">{c.colHandling}</th>
              <th className="is-num">{c.colAdat}</th>
              <th className="is-num">{c.colFreight}</th>
              <th className="is-num">{c.colNet}</th>
              <th className="is-num">{c.colBreakEven}</th>
              <th className="is-num">{c.colV80}</th>
              <th>{c.colArrivals}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.isBlocked ? 'is-blocked' : ''}>
                <td>
                  <strong>{r.name}</strong>
                  {r.isBlocked ? <span className="bd-row-flag">Gate 1 blocked</span> : null}
                </td>
                <td className="bd-num">{r.km}</td>
                <td>
                  <span
                    className={`bd-vstate ${
                      r.varietyState === 'Exact Match' ? 'is-ok' : 'is-bad'
                    }`}
                  >
                    {r.varietyState} · {r.variety}
                  </span>
                </td>
                <td>
                  <span className="bd-prov">{r.provenance}</span>
                </td>
                <td className="bd-num">{r.priceDate}</td>
                <td className="bd-num">{r.fetchedAt}</td>
                <td className="bd-num">{formatINR(r.modalPrice)}</td>
                <td className="bd-num">{r.saleableQty.toFixed(3)}</td>
                <td className="bd-num">{formatINR(r.spoilageLoss)}</td>
                <td className="bd-num">{formatINR(r.hamaliTolai)}</td>
                <td className="bd-num">
                  {(r.adatRate * 100).toFixed(0)}% · {formatINR(r.adatAmount)}
                </td>
                <td className="bd-num">{formatINR(r.freight)}</td>
                <td className="bd-num">
                  <strong>{r.isBlocked ? 'Excluded' : formatINR(r.netCash)}</strong>
                </td>
                <td className="bd-num">
                  {r.breakEvenPrice ? `${formatINR(r.breakEvenPrice)}` : '—'}
                </td>
                <td className="bd-num">±{formatINR(r.v80)}</td>
                <td>{r.arrivals}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
