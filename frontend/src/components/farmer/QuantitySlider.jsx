import { IconAlert, IconScale } from './Icons'
import { PICKUP_CAPACITY_QTL, formatQtl } from './tempMock'

const MIN_QTY = 1
const MAX_QTY = 20

function toPct(val) {
  return Math.max(0, Math.min(100, ((val - MIN_QTY) / (MAX_QTY - MIN_QTY)) * 100))
}

export default function QuantitySlider({ qty, onChange, qMin, freightMode, t }) {
  const showSplit = freightMode === 'whole_truck' && qMin !== null && qMin > MIN_QTY && qMin < MAX_QTY
  const pinPct = showSplit ? toPct(qMin) : 0
  const capPct = toPct(PICKUP_CAPACITY_QTL)
  const isOver = qty > PICKUP_CAPACITY_QTL

  const bump = (delta) => {
    const next = Math.round((qty + delta) * 10) / 10
    onChange(Math.max(MIN_QTY, Math.min(MAX_QTY, next)))
  }

  return (
    <div className="bd-slider-card">
      <div className="bd-slider-head">
        <div>
          <span className="bd-field-label">
            <span className="bd-step-dot">3</span>
            <IconScale size={14} />
            <span>{t.check.sliderLabel}</span>
          </span>
          <div className="bd-slider-val">
            <span className="bd-slider-big bd-num">{formatQtl(qty)}</span>
            <span className="bd-slider-unit">{t.check.qtlFull}</span>
          </div>
        </div>

        <div className="bd-stepper">
          <button
            type="button"
            className="bd-step-btn"
            onClick={() => bump(-0.5)}
            disabled={qty <= MIN_QTY}
            aria-label="Decrease load"
          >
            −
          </button>
          <button
            type="button"
            className="bd-step-btn"
            onClick={() => bump(0.5)}
            disabled={qty >= MAX_QTY}
            aria-label="Increase load"
          >
            +
          </button>
        </div>
      </div>

      {/* Clean two-color track with ONE ochre flip pin (no floating tooltip overlap) */}
      <div className="bd-slider-stage" style={{ padding: '16px 0 30px' }}>
        <div className="bd-track-rail" aria-hidden="true">
          {showSplit ? (
            <>
              <div className="bd-track-left" style={{ width: `${pinPct}%` }} />
              <div
                className="bd-track-right"
                style={{ left: `${pinPct}%`, width: `${100 - pinPct}%` }}
              />
              <div className="bd-pin-below" style={{ left: `${pinPct}%` }}>
                <span className="bd-pin-stem" />
                <span className="bd-pin-label bd-num">{t.check.pinLabel(formatQtl(qMin))}</span>
              </div>
            </>
          ) : (
            <div
              className="bd-track-right"
              style={{ left: 0, width: '100%', borderRadius: '999px' }}
            />
          )}

          <div
            className="bd-cap-tick"
            style={{ left: `${capPct}%` }}
            title="10 qtl pickup limit"
          />
        </div>

        <input
          type="range"
          min={MIN_QTY}
          max={MAX_QTY}
          step={0.1}
          value={qty}
          onChange={(e) => onChange(parseFloat(e.target.value))}
          className="bd-range"
          aria-label={t.check.sliderLabel}
        />
      </div>

      <p className="bd-slider-explain">
        {showSplit
          ? t.check.shortFlipLine(formatQtl(qMin))
          : t.check.noFlipShared}
      </p>

      {isOver && (
        <div className="bd-heavy-warn" role="alert">
          <IconAlert size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>{t.check.heavyWarningTitle}:</strong> {t.check.heavyWarningBody}
          </div>
        </div>
      )}
    </div>
  )
}
