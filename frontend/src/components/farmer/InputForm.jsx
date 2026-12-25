import { useState } from 'react'
import { IconCalendar, IconChevronDown, IconMapPin, IconTruck } from './Icons'
import QuantitySlider from './QuantitySlider'
import { DEFAULT_SPOILAGE_PCT } from './tempMock'

export default function InputForm({ state, analysis, onUpdate, t, lang }) {
  const [settingsOpen, setSettingsOpen] = useState(false)

  const handleDateChange = (val) => {
    if (!val) return
    const parsed = new Date(`${val}T12:00:00`)
    const isSun = !Number.isNaN(parsed.getTime()) && parsed.getDay() === 0
    onUpdate({
      dispatchDate: val,
      dataMode: isSun
        ? 'weekend_gap'
        : state.dataMode === 'weekend_gap'
          ? 'fresh'
          : state.dataMode,
    })
  }

  return (
    <section className="bd-card" aria-label={t.check.loadTitle}>
      <div className="bd-card-head" style={{ marginBottom: 14 }}>
        <div>
          <h2 className="bd-section-title">{t.check.loadTitle}</h2>
          <p className="bd-section-sub">{t.check.loadSub}</p>
        </div>
      </div>

      <div className="bd-field-grid">
        {/* Step 1: Crop — clean single-line segmented pill box */}
        <div className="bd-field">
          <span className="bd-field-label">
            <span className="bd-step-dot">1</span>
            <span>{t.check.cropLabel}</span>
          </span>
          <div className="bd-crop-seg" role="group" aria-label={t.check.cropLabel}>
            <button type="button" className="bd-crop-seg-btn is-selected">
              {t.check.onion}
            </button>
            <button type="button" className="bd-crop-seg-btn is-disabled" disabled>
              <span>{t.check.tomato}</span>
              <span className="bd-chip-tag">{t.check.round2Short}</span>
            </button>
          </div>
        </div>

        {/* Variety */}
        <div className="bd-field">
          <span className="bd-field-label">{t.check.varietyLabel}</span>
          <div className="bd-crop-seg">
            <button type="button" className="bd-crop-seg-btn is-selected" style={{ flex: 1 }}>
              {t.check.redOnion}
            </button>
          </div>
        </div>

        {/* Step 2: Origin */}
        <div className="bd-field">
          <span className="bd-field-label">
            <span className="bd-step-dot">2</span>
            <IconMapPin size={13} />
            <span>{t.check.originLabel}</span>
          </span>
          <div className="bd-chip-row">
            <button type="button" className="bd-chip is-selected">
              {t.check.dindori}
            </button>
          </div>
        </div>

        {/* Single Clean Travel Date Picker */}
        <div className="bd-field">
          <label className="bd-field-label" htmlFor="bd-travel-date">
            <IconCalendar size={13} />
            <span>{t.check.dateLabel}</span>
          </label>
          <input
            id="bd-travel-date"
            type="date"
            value={state.dispatchDate}
            onChange={(e) => handleDateChange(e.target.value)}
            className={`bd-date-input${analysis.isSunday ? ' is-sunday' : ''}`}
          />
          {analysis.isSunday && (
            <span style={{ fontSize: '0.72rem', fontWeight: 600, color: 'var(--bd-ochre-ink)' }}>
              {t.check.sundayPickedHint}
            </span>
          )}
        </div>
      </div>

      {/* Simplified Clean Two-Zone Load Slider */}
      <QuantitySlider
        qty={state.qty}
        onChange={(qty) => onUpdate({ qty })}
        qMin={analysis.qMin}
        freightMode={state.freightMode}
        t={t}
      />

      {/* Collapsible Vehicle Rent & Fees Drawer */}
      <button
        type="button"
        className="bd-collapse-btn"
        aria-expanded={settingsOpen}
        onClick={() => setSettingsOpen((prev) => !prev)}
      >
        <span style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
          <IconTruck size={18} />
          <span>
            {t.check.settingsToggle}
            <span className="bd-collapse-hint">{t.check.settingsHint}</span>
          </span>
        </span>
        <span className={`bd-collapse-chevron${settingsOpen ? ' is-open' : ''}`}>
          <IconChevronDown size={18} />
        </span>
      </button>

      {settingsOpen && (
        <div className="bd-collapse-body">
          <div className="bd-field">
            <span className="bd-field-label">{t.check.freightModeLabel}</span>
            <div className="bd-seg-2" role="group">
              <button
                type="button"
                className={`bd-seg-opt${state.freightMode === 'whole_truck' ? ' is-active' : ''}`}
                onClick={() => onUpdate({ freightMode: 'whole_truck' })}
              >
                {t.check.fullPickup}
              </button>
              <button
                type="button"
                className={`bd-seg-opt${state.freightMode === 'per_quintal' ? ' is-active' : ''}`}
                onClick={() => onUpdate({ freightMode: 'per_quintal' })}
              >
                {t.check.perQuintal}
              </button>
            </div>
          </div>

          <div
            className={`bd-switch-row${state.roundTrip ? ' is-on' : ''}`}
            onClick={() => onUpdate({ roundTrip: !state.roundTrip })}
          >
            <div>
              <div className="bd-switch-title">{t.check.roundTripLabel}</div>
              <div className="bd-switch-desc">{t.check.roundTripSub}</div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={state.roundTrip}
              className="bd-switch"
              onClick={(e) => {
                e.stopPropagation()
                onUpdate({ roundTrip: !state.roundTrip })
              }}
            >
              <span className="bd-switch-knob" />
            </button>
          </div>

          <div className="bd-field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <label className="bd-field-label" htmlFor="bd-custom-rent">
                {t.check.customRentLabel}
              </label>
              {state.customRent !== '' && (
                <button
                  type="button"
                  className="bd-link-btn"
                  onClick={() => onUpdate({ customRent: '' })}
                >
                  {t.check.resetAuto}
                </button>
              )}
            </div>
            <input
              id="bd-custom-rent"
              type="number"
              inputMode="numeric"
              min="0"
              step="50"
              placeholder={t.check.customRentPlaceholder}
              value={state.customRent}
              onChange={(e) => onUpdate({ customRent: e.target.value })}
              className="bd-num-input"
            />
          </div>

          <div className="bd-field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <label className="bd-field-label" htmlFor="bd-loss-pct">
                {t.check.travelLossLabel}
              </label>
              {Number(state.spoilagePct) !== DEFAULT_SPOILAGE_PCT && (
                <button
                  type="button"
                  className="bd-link-btn"
                  onClick={() => onUpdate({ spoilagePct: DEFAULT_SPOILAGE_PCT })}
                >
                  {t.check.resetAuto}
                </button>
              )}
            </div>
            <input
              id="bd-loss-pct"
              type="number"
              inputMode="decimal"
              min="0"
              max="15"
              step="0.1"
              value={state.spoilagePct}
              onChange={(e) =>
                onUpdate({ spoilagePct: e.target.value === '' ? 0 : parseFloat(e.target.value) })
              }
              className="bd-num-input"
            />
            <span style={{ fontSize: '0.72rem', color: 'var(--bd-ink-soft)' }}>
              {t.check.travelLossSub}
            </span>
          </div>

          <div className="bd-field">
            <span className="bd-field-label">{t.check.agentFeeTitle}</span>
            <p style={{ margin: 0, fontSize: '0.73rem', color: 'var(--bd-ink-soft)' }}>
              {t.check.agentFeeNote}
            </p>
            <div className="bd-fee-list">
              <div
                className={`bd-switch-row${state.lasalgaonAdat ? ' is-ochre' : ''}`}
                onClick={() => onUpdate({ lasalgaonAdat: !state.lasalgaonAdat })}
              >
                <div>
                  <div className="bd-switch-title">{t.check.lasalgaonFeeLabel}</div>
                  <div className="bd-switch-desc">
                    {state.lasalgaonAdat ? t.check.lasalgaonFeeOn : t.check.lasalgaonFeeOff}
                  </div>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={state.lasalgaonAdat}
                  className="bd-switch is-ochre"
                  onClick={(e) => {
                    e.stopPropagation()
                    onUpdate({ lasalgaonAdat: !state.lasalgaonAdat })
                  }}
                >
                  <span className="bd-switch-knob" />
                </button>
              </div>

              <div className="bd-fee-item-muted">
                <span>{lang === 'mr' ? 'पिंपळगाव बसवंत' : 'Pimpalgaon Baswant'}</span>
                <span>{t.check.unverifiedFee}</span>
              </div>
              <div className="bd-fee-item-muted">
                <span>{lang === 'mr' ? 'येवला' : 'Yeola'}</span>
                <span>{t.check.unverifiedFee}</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
