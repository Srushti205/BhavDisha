import { useState } from 'react'
import { IconAlert, IconCheckCircle, IconClock, IconMapPin, IconPhone } from './Icons'
import { APMC_CONTACTS, formatINR, formatQtl } from './tempMock'

const QUICK_OFFERS = [1900, 2100, 2300]

export default function BuyersContactsTab({ analysis, t, lang }) {
  const [offer, setOffer] = useState('2100')
  const { winner, qty } = analysis

  const numeric = offer.trim() === '' ? null : parseFloat(offer)
  const isValid = numeric !== null && Number.isFinite(numeric) && numeric > 0
  const buyerTotal = isValid ? numeric * qty : 0
  const mandiNet = winner ? winner.netCash : 0
  const diff = isValid ? buyerTotal - mandiNet : 0
  const breakEven = winner && qty > 0 ? mandiNet / qty : 0

  let tone = 'is-tie'
  let headline = t.buyers.almostTie
  let detail = ''
  if (isValid && diff > 50) {
    tone = 'is-trader'
    headline = t.buyers.traderWins(formatINR(diff))
    detail = t.buyers.traderDetail(formatINR(buyerTotal), formatINR(mandiNet), winner.shortName)
  } else if (isValid && diff < -50) {
    tone = 'is-mandi'
    headline = t.buyers.mandiWins(formatINR(Math.abs(diff)))
    detail = t.buyers.mandiDetail(winner.name, formatINR(buyerTotal), formatINR(mandiNet))
  } else if (isValid) {
    detail = t.buyers.detailLine(
      formatQtl(qty),
      formatINR(numeric),
      formatINR(buyerTotal),
      winner.name,
      formatINR(mandiNet),
    )
  }

  return (
    <div className="bd-buyers-stack">
      {/* Split Trader Offer Checker with Farmer Photo */}
      <section className="bd-trader-split" aria-label={t.buyers.title}>
        <div className="bd-trader-form">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
            <div>
              <h1 className="bd-section-title" style={{ fontSize: '1.42rem' }}>{t.buyers.title}</h1>
              <p className="bd-section-sub" style={{ marginBottom: 16 }}>{t.buyers.sub}</p>
            </div>
            {offer && (
              <button type="button" className="bd-link-btn" onClick={() => setOffer('')}>
                {t.buyers.clearBtn}
              </button>
            )}
          </div>

          <label
            htmlFor="bd-trader-offer"
            className="bd-field-label"
            style={{ display: 'block', marginBottom: 6 }}
          >
            {t.buyers.inputLabel}
          </label>

          <div className="bd-offer-box">
            <span style={{ fontWeight: 800, fontSize: '1.2rem', color: 'var(--bd-forest-deep)' }}>₹</span>
            <input
              id="bd-trader-offer"
              type="number"
              inputMode="numeric"
              min="0"
              step="10"
              placeholder={String(Math.round(breakEven / 10) * 10)}
              value={offer}
              onChange={(e) => setOffer(e.target.value)}
              className="bd-offer-input"
            />
            <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--bd-ink-muted)', whiteSpace: 'nowrap' }}>
              {t.buyers.perQtlSuffix}
            </span>
          </div>

          {/* 3 One-Click Quick Offer Chips */}
          <div className="bd-quick-offers" role="group" aria-label="Quick offer presets">
            {QUICK_OFFERS.map((amt) => (
              <button
                key={amt}
                type="button"
                className={`bd-quick-chip${Number(offer) === amt ? ' is-active' : ''}`}
                onClick={() => setOffer(String(amt))}
              >
                {formatINR(amt)}
              </button>
            ))}
          </div>

          {/* Prominent Instant Color-Coded Verdict Box */}
          {isValid ? (
            <div className={`bd-offer-result ${tone}`} role="status" aria-live="polite">
              <div className="bd-offer-result-row">
                {tone === 'is-trader' ? <IconCheckCircle size={20} /> : <IconAlert size={20} />}
                <h2 className="bd-offer-headline bd-num">{headline}</h2>
              </div>
              <p style={{ margin: '4px 0 0', fontSize: '0.88rem', lineHeight: 1.45 }} className="bd-num">
                {detail}
              </p>
            </div>
          ) : (
            <p style={{ margin: '14px 0 0', fontSize: '0.84rem', color: 'var(--bd-ink-muted)' }} className="bd-num">
              {t.buyers.breakEvenHint(formatINR(breakEven), formatQtl(qty), winner.name)}
            </p>
          )}
        </div>

        <div className="bd-trader-photo">
          <img
            src="/card-farmer.jpg"
            alt="Maharashtra farmer checking onion market rates on his phone"
            loading="lazy"
          />
          <div className="bd-trader-photo-caption">{t.buyers.farmerPhotoCaption}</div>
        </div>
      </section>

      {/* Uniform-Height APMC & FPO Directory */}
      <section aria-label={t.buyers.directoryTitle}>
        <div className="bd-card-head" style={{ marginBottom: 14 }}>
          <div>
            <h2 className="bd-section-title" style={{ fontSize: '1.32rem' }}>{t.buyers.directoryTitle}</h2>
            <p className="bd-section-sub">{t.buyers.directorySub}</p>
          </div>
          <span className="bd-tag is-ochre">{t.buyers.refBadge}</span>
        </div>

        <div className="bd-contacts-grid">
          {APMC_CONTACTS.map((c) => (
            <article key={c.id} className="bd-contact-card">
              <div className="bd-contact-head">
                <h3 className="bd-contact-name">{lang === 'mr' ? c.nameMr : c.nameEn}</h3>
                <span className={`bd-tag${c.type === 'FPO' ? ' is-ochre' : ''}`}>{c.type}</span>
              </div>

              <span className="bd-hours-pill">
                <IconClock size={13} />
                <span>{lang === 'mr' ? c.hoursMr : c.hoursEn}</span>
              </span>

              <div className="bd-contact-meta">
                <IconMapPin size={14} />
                <span>{lang === 'mr' ? c.locationMr : c.locationEn}</span>
              </div>

              <p className="bd-contact-desc">
                {lang === 'mr' ? c.noteMr : c.noteEn}
              </p>

              <a href={`tel:${c.phone.replace(/[^0-9+]/g, '')}`} className="bd-call-btn bd-call-sleek">
                <IconPhone size={15} />
                <span>{c.phone}</span>
              </a>
            </article>
          ))}
        </div>
      </section>
    </div>
  )
}
