import { useState } from 'react'
import { formatINR, formatQtl } from './tempMock'

export default function PrivateBuyerBox({ winner, qty, t }) {
  const [offer, setOffer] = useState('')
  const numeric = offer.trim() === '' ? null : parseFloat(offer)
  const isValid = numeric !== null && Number.isFinite(numeric) && numeric > 0
  const buyerTotal = isValid ? numeric * qty : 0
  const mandiNet = winner ? winner.netCash : 0
  const diff = isValid ? buyerTotal - mandiNet : 0
  const breakEven = winner && qty > 0 ? mandiNet / qty : 0

  let tone = 'is-tie'
  let headline = t.buyers.almostTie
  if (isValid && diff > 50) {
    tone = 'is-trader'
    headline = t.buyers.traderWins(formatINR(diff))
  } else if (isValid && diff < -50) {
    tone = 'is-mandi'
    headline = t.buyers.mandiWins(winner.shortName, formatINR(Math.abs(diff)))
  }

  return (
    <section className="bd-card" aria-label={t.buyers.title}>
      <div className="bd-card-head" style={{ marginBottom: 12 }}>
        <div>
          <h2 className="bd-section-title">{t.buyers.title}</h2>
          <p className="bd-section-sub">{t.buyers.sub}</p>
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
        <span style={{ fontWeight: 800, fontSize: '1.15rem', color: 'var(--bd-forest)' }}>₹</span>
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

      {isValid ? (
        <div className={`bd-offer-result ${tone}`} role="status" aria-live="polite">
          <h3 className="bd-offer-headline bd-num">{headline}</h3>
          <p style={{ margin: 0, fontSize: '0.86rem' }} className="bd-num">
            {t.buyers.detailLine(
              formatQtl(qty),
              formatINR(numeric),
              formatINR(buyerTotal),
              winner.name,
              formatINR(mandiNet),
            )}
          </p>
        </div>
      ) : (
        <p style={{ margin: '12px 0 0', fontSize: '0.82rem', color: 'var(--bd-ink-muted)' }} className="bd-num">
          {t.buyers.breakEvenHint(formatINR(breakEven), formatQtl(qty), winner.name)}
        </p>
      )}
    </section>
  )
}
