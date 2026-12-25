import { IconClipboard } from './Icons'

/**
 * Clean judge-ready integration card for Member 4's Audit & Backtest module.
 */
export default function JudgeAuditSlot({ t }) {
  return (
    <section className="bd-audit-slot" aria-label={t.audit.title}>
      <div className="bd-audit-icon">
        <IconClipboard size={26} />
      </div>
      <span className="bd-tag is-ochre">{t.audit.badge}</span>
      <h1 className="bd-section-title" style={{ fontSize: '1.55rem', marginTop: 12 }}>
        {t.audit.title}
      </h1>
      <p className="bd-section-sub" style={{ maxWidth: 560, margin: '8px auto 0' }}>
        {t.audit.sub}
      </p>

      <div className="bd-audit-pillars">
        {t.audit.items.map((item) => (
          <div key={item.title} className="bd-audit-pillar">
            <h3>{item.title}</h3>
            <p>{item.desc}</p>
          </div>
        ))}
      </div>
    </section>
  )
}
