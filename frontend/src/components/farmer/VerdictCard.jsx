import { useState } from 'react'
import { IconAlert, IconArrowRight, IconCheck, IconCheckCircle, IconChevronDown, IconPhone } from './Icons'
import { formatINR, formatQtl } from './tempMock'
import { useAnimatedNumber } from './useAnimatedNumber'

export default function VerdictCard({ analysis, t, onOpenContacts, onOpenCompare }) {
  const [showBreakdown, setShowBreakdown] = useState(false)
  const [activeStepId, setActiveStepId] = useState(null)

  const {
    winner,
    runnerUp,
    lead,
    verdict,
    checkSteps,
    effectiveDataMode,
    v80Alert,
    saleableQty,
    qty,
    spoilageLossQtl,
    freightMode,
    roundTrip,
  } = analysis

  const animatedCash = useAnimatedNumber(winner ? winner.netCash : 0, 320)
  const animatedLead = useAnimatedNumber(lead, 300)

  if (!winner) return null

  const stateClass = `state-${verdict.state}`
  const isUrgent = verdict.state === 'call_first'

  const statusChipText =
    effectiveDataMode === 'stale'
      ? t.check.oldChip(winner.dateLabel)
      : effectiveDataMode === 'weekend_gap'
        ? t.check.holidayChip(winner.dateLabel)
        : t.check.freshChip(winner.dateLabel)

  const stepLabel = (step) => {
    if (step.id === 'sameType') return t.steps.sameType
    if (step.id === 'freshRate') {
      return step.status === 'bad'
        ? t.steps.oldRate
        : step.status === 'warn'
          ? t.steps.holidayGap
          : t.steps.freshRate
    }
    if (step.id === 'worthTrip') return step.status === 'warn' ? t.steps.closeGap : t.steps.worthTrip
    return step.status === 'bad' ? t.steps.highSwing : t.steps.steadyRecord
  }

  const activeStepObj = activeStepId ? checkSteps.find((s) => s.id === activeStepId) : null
  const activeStepTip = activeStepObj ? t.stepTips?.[activeStepObj.id]?.[activeStepObj.status] : null

  return (
    <article className={`bd-patti bd-patti-sticky ${stateClass}`} aria-label={t.check.pattiLabel}>
      {/* Zone A: Deep Forest Green Header */}
      <div className="bd-patti-head">
        <div className="bd-patti-verdict-row">
          <span className="bd-verdict-pill">
            {verdict.state === 'clear_winner' ? (
              <IconCheckCircle size={15} />
            ) : (
              <IconAlert size={15} />
            )}
            <span>{t.verdicts[verdict.state]}</span>
          </span>
          <span className="bd-patti-kicker">{t.check.pattiLabel}</span>
        </div>

        <div className="bd-patti-hero">
          <div>
            <h2 className="bd-patti-market">{winner.name}</h2>
            <div className="bd-patti-meta bd-num">
              {winner.distanceKm} {t.check.distanceUnit} · {t.check.rateLabel}{' '}
              {formatINR(winner.modalPrice)}/{t.check.qtlUnit}
            </div>
          </div>

          <div className="bd-patti-cash-box">
            <div className="bd-patti-cash-lbl">{t.check.cashTakeHome}</div>
            <div className="bd-patti-cash bd-num">{formatINR(animatedCash)}</div>
            {runnerUp && (
              <div className="bd-patti-lead bd-num">
                {t.check.moreThan(formatINR(animatedLead), runnerUp.shortName)}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Perforated receipt divider */}
      <div className="bd-perf-white" aria-hidden="true">
        <div className="bd-perf-line" />
      </div>

      {/* Zone B: Crisp White Middle Box */}
      <div className="bd-patti-mid">
        <div className="bd-status-pills">
          <span className={`bd-spill tone-${verdict.freshnessTone}`}>{statusChipText}</span>
          <span className="bd-spill">{t.check.pillDemoSaved}</span>
        </div>

        <p className="bd-patti-summary">{verdict.summary}</p>

        {/* Equal-height 4-column check badges */}
        <div
          className="bd-step-bar-4"
          aria-label="4-step market check"
          onMouseLeave={() => setActiveStepId(null)}
        >
          {checkSteps.map((step, i) => (
            <button
              key={step.id}
              type="button"
              className={`bd-step-badge is-${step.status}`}
              onMouseEnter={() => setActiveStepId(step.id)}
              onFocus={() => setActiveStepId(step.id)}
              onClick={() => setActiveStepId((prev) => (prev === step.id ? null : step.id))}
            >
              <span className="bd-step-badge-num">
                {i + 1}. {step.status === 'ok' ? <IconCheck size={13} /> : <IconAlert size={13} />}
              </span>
              <span className="bd-step-badge-lbl">{stepLabel(step)}</span>
            </button>
          ))}
        </div>

        {activeStepTip && (
          <div className="bd-step-tip-box" role="status">
            {activeStepTip}
          </div>
        )}
      </div>

      {/* Zone C: Bottom Action Strip (equal height buttons side-by-side) */}
      <div className="bd-patti-foot">
        <div className="bd-patti-action-row">
          <button
            type="button"
            className="bd-breakdown-toggle"
            aria-expanded={showBreakdown}
            onClick={() => setShowBreakdown((v) => !v)}
          >
            <span>{showBreakdown ? t.check.hideBreakdownBtn : t.check.viewBreakdownBtn}</span>
            <span className={`bd-collapse-chevron${showBreakdown ? ' is-open' : ''}`}>
              <IconChevronDown size={16} />
            </span>
          </button>

          {isUrgent ? (
            <button type="button" className="bd-btn-urgent bd-action-eq" onClick={onOpenContacts}>
              <IconPhone size={15} />
              <span>{t.buyers.directoryTitle.split(' ')[0]}</span>
            </button>
          ) : (
            <button
              type="button"
              className="bd-btn-primary bd-action-eq"
              onClick={onOpenCompare}
            >
              <span>{t.check.seeGraphsCta}</span>
              <IconArrowRight size={15} />
            </button>
          )}
        </div>

        {showBreakdown && (
          <div className="bd-breakdown-drawer" style={{ marginTop: 12 }}>
            <div className="bd-status-pills">
              <span className={`bd-spill${v80Alert || effectiveDataMode === 'stale' ? ' tone-stale' : ' tone-fresh'}`}>
                {v80Alert || effectiveDataMode === 'stale'
                  ? t.check.pillTrendSwing
                  : t.check.pillTrendSteady}
              </span>
              <span className="bd-spill">
                {winner.rushStatus === 'normal'
                  ? t.check.pillRushNormal
                  : t.check.pillRushUnavailable}
              </span>
            </div>

            {verdict.alert && (
              <div className="bd-patti-alert" role="note">
                {verdict.alert}
              </div>
            )}

            <div className="bd-receipt" style={{ borderTop: 0, paddingTop: 0 }}>
              <div className="bd-rline">
                <span>
                  {t.check.grossLine(saleableQty.toFixed(3), formatINR(winner.modalPrice))}
                </span>
                <span className="bd-num">{formatINR(winner.grossAfterLoss)}</span>
              </div>
              <div className="bd-rline">
                <span>{t.check.lossLine(formatQtl(qty), spoilageLossQtl.toFixed(3))}</span>
                <span>{t.check.includedInSale}</span>
              </div>
              <div className="bd-rline">
                <span>
                  {freightMode === 'whole_truck'
                    ? t.check.rentFullLine(winner.distanceKm, roundTrip)
                    : t.check.rentSharedLine(formatQtl(qty))}
                </span>
                <span className="bd-num">−{formatINR(winner.freight)}</span>
              </div>
              <div className="bd-rline">
                <span>{t.check.loadingLine(formatQtl(qty))}</span>
                <span className="bd-num">−{formatINR(winner.hamaliTolai)}</span>
              </div>
              <div className="bd-rline">
                <span>
                  {winner.adatRate > 0 ? t.check.feeLine(4) : t.check.feeUnverified}
                </span>
                <span className="bd-num">
                  {winner.adatRate > 0 ? `−${formatINR(winner.adatAmount)}` : '₹0'}
                </span>
              </div>
              <div className="bd-rline is-total">
                <span>{t.check.finalCashLine}</span>
                <span className="bd-num">{formatINR(winner.netCash)}</span>
              </div>
            </div>

            <div className="bd-reminder">
              <IconPhone size={14} style={{ flexShrink: 0, marginTop: 2 }} />
              <span>{t.check.confirmReminder}</span>
            </div>
          </div>
        )}
      </div>
    </article>
  )
}
