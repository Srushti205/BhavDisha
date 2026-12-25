import AblationTable from '../components/audit/AblationTable'
import AuditLedger from '../components/audit/AuditLedger'
import BlockedCard from '../components/audit/BlockedCard'
import DataAuditPanel from '../components/audit/DataAuditPanel'
import { AUDIT_COPY } from '../components/audit/auditCopy'
import { IconClipboard } from '../components/farmer/Icons'
import '../components/audit/audit.css'

export default function EvidenceView({ analysis, lang = 'en' }) {
  const c = AUDIT_COPY[lang] ?? AUDIT_COPY.en
  const targetVariety = analysis?.state?.variety ?? 'Red'

  return (
    <div className="bd-evidence">
      <header className="bd-evidence-head">
        <span className="bd-tag is-ochre">
          <IconClipboard size={13} /> {c.badge}
        </span>
        <h1 className="bd-section-title" style={{ fontSize: '1.55rem', marginTop: 12 }}>
          {c.title}
        </h1>
        <p className="bd-section-sub" style={{ maxWidth: 720, margin: '8px auto 0' }}>
          {c.sub}
        </p>
        <p className="bd-evidence-demo">{c.demoNote}</p>
      </header>

      <AuditLedger analysis={analysis} lang={lang} />
      <BlockedCard blocked={analysis?.blocked ?? []} targetVariety={targetVariety} lang={lang} />
      <DataAuditPanel lang={lang} />
      <AblationTable lang={lang} />
    </div>
  )
}
