import { IconShieldOff } from './Icons'
import { formatINR } from './tempMock'

export default function MandiList({ analysis, t, onToggleSameType }) {
  const { eligible, blocked, winner, varietyGate } = analysis
  const maxHeadline = Math.max(1, ...eligible.map((m) => m.headlineGross))

  return (
    <section className="bd-card" aria-label={t.compare.moneyTitle}>
      <div className="bd-card-head">
        <div>
          <h2 className="bd-section-title">{t.compare.moneyTitle}</h2>
          <p className="bd-section-sub">{t.compare.moneySub}</p>
        </div>

        <div className="bd-legend-row" aria-hidden="true">
          <span className="bd-leg-item">
            <span className="bd-swatch cash" /> {t.compare.legendCash}
          </span>
          <span className="bd-leg-item">
            <span className="bd-swatch rent" /> {t.compare.legendRent}
          </span>
          <span className="bd-leg-item">
            <span className="bd-swatch loss" /> {t.compare.lossAndFeesLabel}
          </span>
        </div>
      </div>

      <div className="bd-money-list">
        {eligible.map((mandi, idx) => {
          const isWinner = winner && mandi.id === winner.id
          const cashVal = Math.max(0, mandi.netCash)
          const lossFeesVal = mandi.spoilageValue + mandi.hamaliTolai + mandi.adatAmount
          const cashPct = (cashVal / maxHeadline) * 100
          const rentPct = (mandi.freight / maxHeadline) * 100
          const lossFeesPct = (lossFeesVal / maxHeadline) * 100

          return (
            <article
              key={mandi.id}
              className={`bd-mbox${isWinner ? ' is-winner' : ''}`}
            >
              {/* Crisp Header Row */}
              <div className="bd-mbox-head">
                <div>
                  <h3 className="bd-money-name">
                    <span className="bd-rank-num">#{idx + 1}</span>
                    <span>{mandi.name}</span>
                    {isWinner && <span className="bd-tag bd-tag-winner">{t.compare.winnerBadge}</span>}
                    {mandi.adatRate > 0 && <span className="bd-tag is-ochre">4% Adat</span>}
                    {mandi.varietyMismatch && (
                      <span className="bd-tag is-terra">{t.compare.unverifiedTypeTag}</span>
                    )}
                  </h3>
                  <div className="bd-money-sub bd-num">
                    {mandi.isDistanceEstimated ? '~' : ''}
                    {mandi.distanceKm} km · {t.check.rateLabel} {formatINR(mandi.modalPrice)}/{t.check.qtlUnit}
                  </div>
                </div>

                <div className="bd-money-right">
                  <div className="bd-money-cash bd-num">{formatINR(mandi.netCash)}</div>
                  <div className="bd-mbox-cash-lbl">{t.check.cashTakeHome}</div>
                  {!isWinner && (
                    <span className="bd-mbox-delta is-minus bd-num">
                      {t.compare.lessThanBest(formatINR(Math.abs(mandi.diffVsWinner)))}
                    </span>
                  )}
                </div>
              </div>

              {/* Clean Horizontal Stacked Bar (Olive = Cash, Ochre = Rent, Grey = Loss & Fees) */}
              <div
                className="bd-stack-bar"
                role="img"
                aria-label={`${mandi.name}: Cash ${formatINR(mandi.netCash)}, Rent ${formatINR(
                  mandi.freight,
                )}, Loss and fees ${formatINR(lossFeesVal)}`}
              >
                <div className="bd-seg-cash" style={{ width: `${cashPct}%` }} />
                <div className="bd-seg-rent" style={{ width: `${rentPct}%` }} />
                <div className="bd-seg-loss" style={{ width: `${lossFeesPct}%` }} />
              </div>

              {/* Compact 3-Column Mini-Summary Row (no duplicate tooltip!) */}
              <div className="bd-mbox-stats bd-num">
                <div className="bd-mstat">
                  <span className="bd-mstat-lbl">
                    <span className="bd-swatch cash" /> {t.compare.legendCash}
                  </span>
                  <strong>{formatINR(mandi.netCash)}</strong>
                </div>
                <div className="bd-mstat">
                  <span className="bd-mstat-lbl">
                    <span className="bd-swatch rent" /> {t.compare.legendRent}
                  </span>
                  <strong>{formatINR(mandi.freight)}</strong>
                </div>
                <div className="bd-mstat">
                  <span className="bd-mstat-lbl">
                    <span className="bd-swatch loss" /> {t.compare.lossAndFeesLabel}
                  </span>
                  <strong>{formatINR(lossFeesVal)}</strong>
                </div>
                {!isWinner && mandi.breakEvenPrice && (
                  <div className="bd-mstat bd-mstat-be">
                    <span className="bd-mstat-lbl" style={{ color: 'var(--bd-ochre-ink)' }}>
                      {t.compare.neededToMatch(
                        formatINR(mandi.breakEvenPrice),
                        mandi.breakEvenPrice > mandi.modalPrice
                          ? formatINR(mandi.breakEvenPrice - mandi.modalPrice)
                          : null,
                      )}
                    </span>
                  </div>
                )}
              </div>
            </article>
          )
        })}

        {blocked.map((mandi) => (
          <div key={mandi.id} className="bd-mbox is-skipped">
            <div className="bd-mbox-head" style={{ marginBottom: 0 }}>
              <div>
                <h3 className="bd-money-name">
                  <span className="bd-tag is-terra" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <IconShieldOff size={12} />
                    <span>{t.compare.skippedBadge}</span>
                  </span>
                  <span>{mandi.name}</span>
                </h3>
                <div className="bd-money-sub bd-num">
                  {t.compare.skippedNote(formatINR(mandi.modalPrice))}
                </div>
              </div>
              <button
                type="button"
                className="bd-btn-secondary"
                style={{ padding: '8px 13px', fontSize: '0.77rem' }}
                onClick={() => onToggleSameType(false)}
              >
                {t.compare.compareAnywayBtn}
              </button>
            </div>
          </div>
        ))}

        {!varietyGate && (
          <div style={{ textAlign: 'right' }}>
            <button
              type="button"
              className="bd-link-btn"
              onClick={() => onToggleSameType(true)}
            >
              {t.compare.turnGateOnBtn}
            </button>
          </div>
        )}
      </div>
    </section>
  )
}
