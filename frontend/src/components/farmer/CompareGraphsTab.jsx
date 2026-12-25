import { IconShieldCheck, IconShieldOff } from './Icons'
import MandiList from './MandiList'
import { computeTripAnalysis, formatINR } from './tempMock'

const LOAD_PRESETS = [
  { qty: 5, key: 'loadHalfTitle' },
  { qty: 10, key: 'loadFullTitle' },
  { qty: 15, key: 'loadLargeTitle' },
]

export default function CompareGraphsTab({
  analysis,
  state,
  t,
  lang,
  onToggleSameType,
  onJumpLoad,
}) {
  const { varietyGate, qty: currentQty } = analysis
  const trapFullPickup = 2240
  const trapAvgPretend = 1120
  const trapHiddenGap = trapFullPickup - trapAvgPretend

  // Dynamically compute the 3 Load Size Check cards from current fees/rent/date settings
  const loadCards = LOAD_PRESETS.map(({ qty, key }) => {
    const res = computeTripAnalysis({ ...state, qty }, lang)
    const pim = res.allMandis.find((m) => m.id === 'pimpalgaon')
    const las = res.allMandis.find((m) => m.id === 'lasalgaon')
    const pimWins = pim.netCash >= las.netCash
    const leadAmt = Math.abs(las.netCash - pim.netCash)
    const isClose = leadAmt <= 500

    let note = ''
    if (qty === 15) {
      note = t.compare.loadLargeNote(formatINR(leadAmt))
    } else if (pimWins) {
      note = isClose ? t.compare.loadCloseCall(formatINR(leadAmt)) : t.compare.loadStayNear
    } else {
      note = isClose
        ? t.compare.loadCloseCall(formatINR(leadAmt))
        : t.compare.loadDrivePays(formatINR(leadAmt))
    }

    return {
      qty,
      title: t.compare[key],
      pim,
      las,
      winner: pimWins ? pim : las,
      pimWins,
      note,
      isCurrent: Math.abs(currentQty - qty) < 0.05,
    }
  })

  return (
    <div className="bd-compare-stack">
      <div>
        <h1 className="bd-section-title" style={{ fontSize: '1.55rem' }}>{t.compare.title}</h1>
        <p className="bd-section-sub">{t.compare.sub}</p>
      </div>

      {/* Match Same Type Only Toggle Banner */}
      <div className={`bd-gate-banner${varietyGate ? '' : ' is-off'}`}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {varietyGate ? <IconShieldCheck size={20} /> : <IconShieldOff size={20} />}
          <div>
            <strong style={{ fontSize: '0.92rem', color: 'var(--bd-forest-deep)' }}>
              {t.compare.sameTypeLabel}: {varietyGate ? 'ON' : 'OFF'}
            </strong>
            <div style={{ fontSize: '0.8rem', color: 'var(--bd-ink-muted)' }}>
              {varietyGate ? t.compare.sameTypeOnDesc : t.compare.sameTypeOffDesc}
            </div>
          </div>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={varietyGate}
          className="bd-switch"
          onClick={() => onToggleSameType(!varietyGate)}
          aria-label={t.compare.sameTypeLabel}
        >
          <span className="bd-switch-knob" />
        </button>
      </div>

      {/* Visual 1: Animated "Where Your Money Goes" Bars */}
      <MandiList analysis={analysis} t={t} onToggleSameType={onToggleSameType} />

      {/* Visual 2: Clean 3-Card "Load Size Check" (replaces diagonal line chart) */}
      <section className="bd-card" aria-label={t.compare.loadCheckTitle}>
        <div className="bd-card-head">
          <div>
            <h2 className="bd-section-title">{t.compare.loadCheckTitle}</h2>
            <p className="bd-section-sub">{t.compare.loadCheckSub}</p>
          </div>
        </div>

        <div className="bd-load-check-grid">
          {loadCards.map((card) => (
            <button
              key={card.qty}
              type="button"
              className={`bd-load-card${card.pimWins ? ' is-pimpalgaon' : ''}${
                card.isCurrent ? ' is-current' : ''
              }`}
              onClick={() => onJumpLoad(card.qty)}
            >
              <div className="bd-load-card-head">
                <div>
                  <h3 className="bd-load-card-title">{card.title}</h3>
                  <span className="bd-load-card-qtl bd-num">
                    {card.qty} {t.check.qtlFull}
                  </span>
                </div>
                {card.isCurrent && (
                  <span className="bd-tag">{t.compare.loadCurrentBadge}</span>
                )}
              </div>

              <div className="bd-load-winner-box">
                <div className="bd-load-winner-label">{t.compare.bestBadge}</div>
                <div className="bd-load-winner-name">{card.winner.shortName}</div>
                <div className="bd-num" style={{ fontSize: '1.35rem', fontWeight: 800, color: 'var(--bd-forest-deep)' }}>
                  {formatINR(card.winner.netCash)}
                </div>
              </div>

              <div className="bd-load-compare-rows bd-num">
                <div className={`bd-load-row${!card.pimWins ? ' is-top' : ''}`}>
                  <span>{lang === 'mr' ? 'लासलगाव' : 'Lasalgaon'}</span>
                  <span>{formatINR(card.las.netCash)}</span>
                </div>
                <div className={`bd-load-row${card.pimWins ? ' is-top' : ''}`}>
                  <span>{lang === 'mr' ? 'पिंपळगाव' : 'Pimpalgaon'}</span>
                  <span>{formatINR(card.pim.netCash)}</span>
                </div>
              </div>

              <p className="bd-load-note">{card.note}</p>
              <span className="bd-load-cta">{t.compare.loadTapHint}</span>
            </button>
          ))}
        </div>
      </section>

      {/* Visual 3: Deep Forest Green Trap Callout */}
      <section className="bd-trap-band" aria-label={t.compare.trapTitle}>
        <h2 className="bd-section-title" style={{ fontSize: '1.3rem' }}>{t.compare.trapTitle}</h2>
        <p className="bd-section-sub">{t.compare.trapSub}</p>

        <div className="bd-trap-grid">
          <div className="bd-trap-box">
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'rgba(247,245,238,0.78)' }}>
              {t.compare.trapPerQtlFull}
            </div>
            <div className="bd-trap-num bd-num">{formatINR(trapAvgPretend)}</div>
            <div style={{ fontSize: '0.82rem', color: 'rgba(247,245,238,0.72)' }} className="bd-num">
              5 qtl × ₹224/qtl ({t.compare.trapFullTitle})
            </div>
          </div>

          <div className="bd-trap-box is-real">
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#E9C46A' }}>
              {t.compare.trapRealPickup}
            </div>
            <div className="bd-trap-num bd-num">{formatINR(trapFullPickup)}</div>
            <div style={{ fontSize: '0.82rem', color: 'rgba(247,245,238,0.88)' }} className="bd-num">
              ₹448/qtl effective rent (2 × 56 km × ₹20)
            </div>
          </div>
        </div>

        <p style={{ margin: '14px 0 0', fontSize: '0.86rem', fontWeight: 600, color: '#E9C46A' }}>
          {t.compare.trapGapNote(formatINR(trapHiddenGap))}
        </p>
      </section>
    </div>
  )
}
