import { IconArrowRight } from './Icons'
import { DEFAULT_STATE, PRESETS, computeTripAnalysis, formatINR } from './tempMock'

const TONE_DOT = {
  forest: '#E9C46A',
  olive: '#A8D06B',
  ochre: '#F2B950',
  terra: '#E98B7C',
}

export default function HomeTab({ t, lang, onGoCheck, onGoCompare, onSelectPreset }) {
  const sample = computeTripAnalysis(DEFAULT_STATE, lang)

  return (
    <div className="bd-home">
      {/* Full-Bleed Cinematic Hero Card */}
      <section className="bd-hero-cinematic" aria-label="BhavDisha hero banner">
        <img
          src="/hero-farm.jpg"
          alt="Sunrise over Nashik Sahyadri onion farmland"
          className="bd-hero-bg-img"
        />
        <div className="bd-hero-scrim" aria-hidden="true" />

        <div className="bd-hero-content">
          <div>
            <span className="bd-gold-badge">
              <img src="/logo-icon.png" alt="" draggable="false" />
              <span>{t.home.kicker}</span>
            </span>

            <h1 className="bd-hero-title-light">{t.home.heroTitle}</h1>
            <p className="bd-hero-sub-light">{t.home.heroSub}</p>

            <div className="bd-hero-actions">
              <button type="button" className="bd-btn-gold" onClick={onGoCheck}>
                <span>{t.home.ctaPrimary}</span>
              </button>
              <button type="button" className="bd-btn-ghost-light" onClick={onGoCompare}>
                <span>{t.home.ctaSecondary}</span>
                <IconArrowRight size={16} />
              </button>
            </div>
          </div>

          {/* Floating Live Preview Mini-Card */}
          <aside className="bd-hero-float" aria-label="Sample live mandi win">
            <div className="bd-float-kicker">{t.home.samplePreviewLabel}</div>
            <div className="bd-float-top">
              <div>
                <div className="bd-float-market">{sample.winner.name}</div>
                <span className="bd-float-lead bd-num">{t.home.samplePreviewLead}</span>
              </div>
              <div style={{ textAlign: 'right' }}>
                <div style={{ fontSize: '0.68rem', fontWeight: 700, color: 'var(--bd-ink-muted)' }}>
                  {t.home.samplePreviewCash}
                </div>
                <div className="bd-float-cash bd-num">{formatINR(sample.winner.netCash)}</div>
              </div>
            </div>

            <div className="bd-float-rows">
              {sample.eligible.map((m, idx) => (
                <div key={m.id} className={`bd-float-row${idx === 0 ? ' is-best' : ''}`}>
                  <span>
                    {idx + 1}. {m.shortName}{' '}
                    <span style={{ fontSize: '0.73rem', color: 'var(--bd-ink-soft)' }}>
                      ({m.distanceKm} km · {formatINR(m.modalPrice)})
                    </span>
                  </span>
                  <span className="bd-num" style={{ fontWeight: idx === 0 ? 800 : 600 }}>
                    {formatINR(m.netCash)}
                  </span>
                </div>
              ))}
            </div>
          </aside>
        </div>
      </section>

      {/* 3 Lush 16:9 Photo Feature Cards */}
      <section aria-label={t.home.howTitle}>
        <div>
          <h2 className="bd-section-title" style={{ fontSize: '1.5rem' }}>{t.home.howTitle}</h2>
          <p className="bd-section-sub">{t.home.howSub}</p>
        </div>

        <div className="bd-photo-grid">
          {t.home.howCards.map((card) => (
            <article key={card.title} className="bd-photo-card">
              <div className="bd-photo-media">
                <img
                  src={card.image}
                  alt={card.alt}
                  style={{ objectPosition: card.pos }}
                  loading="lazy"
                />
                <span className="bd-photo-badge">{card.badge}</span>
              </div>
              <div className="bd-photo-body">
                <h3>{card.title}</h3>
                <p>{card.desc}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Deep Forest Green "Try Live Examples" Band */}
      <section className="bd-dark-band" aria-label={t.home.demoTitle}>
        <div>
          <h2 className="bd-section-title" style={{ fontSize: '1.45rem' }}>{t.home.demoTitle}</h2>
          <p className="bd-section-sub">{t.home.demoSub}</p>
        </div>

        <div className="bd-demo-grid">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className="bd-demo-card-dark"
              onClick={() => onSelectPreset(preset)}
            >
              <span className="bd-demo-title">
                <span
                  className="bd-demo-dot"
                  style={{ backgroundColor: TONE_DOT[preset.tone] || '#E9C46A' }}
                  aria-hidden="true"
                />
                <span>{lang === 'mr' ? preset.labelMr : preset.labelEn}</span>
              </span>
              <span className="bd-demo-sub">{lang === 'mr' ? preset.subMr : preset.subEn}</span>
              <span className="bd-demo-go">{t.home.tryNow}</span>
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
