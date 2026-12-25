import { useEffect } from 'react'
import { IconClock, IconClose, IconMapPin, IconPhone } from './Icons'
import { APMC_CONTACTS } from './tempMock'

export default function MandiDrawer({ open, onClose }) {
  useEffect(() => {
    if (!open) return
    const handleKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="bd-drawer-root" role="dialog" aria-modal="true" aria-labelledby="bd-drawer-title">
      <div
        className="bd-drawer-backdrop"
        onClick={(e) => {
          if (e.target === e.currentTarget) onClose()
        }}
      >
        <div className="bd-drawer-panel">
          <div className="bd-drawer-head">
            <div>
              <h2 id="bd-drawer-title" className="bd-drawer-title">
                APMC &amp; FPO Contacts · संपर्क यादी
              </h2>
              <span className="bd-drawer-tag">Reference / Demo · नमुना क्रमांक</span>
            </div>
            <button
              type="button"
              className="bd-drawer-close"
              onClick={onClose}
              aria-label="Close contacts drawer"
            >
              <IconClose size={18} />
            </button>
          </div>

          <div className="bd-drawer-body">
            <p
              style={{
                margin: '0 0 4px',
                fontSize: '0.76rem',
                color: 'var(--bd-ink-muted)',
                lineHeight: 1.45,
              }}
            >
              Call before loading small lots on Sundays or when cached data is older than 3 days.
              Phone numbers below are placeholder reference entries for the demo.
            </p>

            {APMC_CONTACTS.map((item) => (
              <div key={item.id} className="bd-contact-card">
                <div className="bd-contact-top">
                  <div>
                    <h3 className="bd-contact-name">{item.nameEn}</h3>
                    <div className="bd-contact-mr">{item.nameMr}</div>
                  </div>
                  <span
                    className={`bd-contact-type${item.type === 'FPO' ? ' is-fpo' : ''}`}
                  >
                    {item.type}
                  </span>
                </div>

                <div className="bd-contact-meta">
                  <IconClock size={13} />
                  <span>{item.hours}</span>
                </div>

                <div className="bd-contact-meta">
                  <IconMapPin size={13} />
                  <span>{item.location}</span>
                </div>

                <p className="bd-contact-note">{item.auctionNote}</p>

                <a
                  href={`tel:${item.phone.replace(/[^0-9+]/g, '')}`}
                  className="bd-call-link"
                >
                  <IconPhone size={14} />
                  <span>{item.phone}</span>
                </a>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
