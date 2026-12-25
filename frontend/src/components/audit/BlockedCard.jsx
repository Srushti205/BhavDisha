import { formatINR } from '../farmer/tempMock'
import { AUDIT_COPY } from './auditCopy'

export default function BlockedCard({ blocked = [], targetVariety = 'Red', lang = 'en' }) {
  const c = AUDIT_COPY[lang] ?? AUDIT_COPY.en

  return (
    <section className="bd-audit-block" aria-label={c.blockedTitle}>
      <h2 className="bd-audit-h2">{c.blockedTitle}</h2>
      <p className="bd-audit-sub">{c.blockedSub}</p>

      {blocked.length === 0 ? (
        <p className="bd-audit-note">{c.blockedNoRows}</p>
      ) : (
        <div className="bd-blocked-grid">
          {blocked.map((row) => (
            <article key={row.id} className="bd-blocked-card">
              <header className="bd-blocked-head">
                <span className="bd-blocked-tag">{c.blockedTag}</span>
                <h3>{row.name}</h3>
              </header>
              <p className="bd-blocked-reason">
                <strong>{c.blockedReason}:</strong> {row.variety} ≠ {targetVariety} (Gate 1 · Variety
                Match)
              </p>
              <dl className="bd-blocked-raw">
                <div>
                  <dt>{c.blockedRaw}</dt>
                  <dd>
                    {c.colModal}: {formatINR(row.modalPrice)}
                  </dd>
                </div>
                <div>
                  <dd>
                    {c.colKm}: {row.distanceKm} km
                  </dd>
                </div>
                <div>
                  <dd>
                    {c.colPriceDate}: {row.dateLabel}
                  </dd>
                </div>
                <div>
                  <dd>{c.colProvenance}: Demo</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
