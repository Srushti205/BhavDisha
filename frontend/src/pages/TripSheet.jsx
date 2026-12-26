import { useCallback, useEffect, useMemo, useState } from 'react'
import BuyersContactsTab from '../components/farmer/BuyersContactsTab'
import CompareGraphsTab from '../components/farmer/CompareGraphsTab'
import HomeTab from '../components/farmer/HomeTab'
import {
  IconCalculator,
  IconChart,
  IconClipboard,
  IconHome,
  IconUsers,
} from '../components/farmer/Icons'
import InputForm from '../components/farmer/InputForm'
import JudgeAuditSlot from '../components/farmer/JudgeAuditSlot'
import VerdictCard from '../components/farmer/VerdictCard'
import { COPY } from '../components/farmer/i18n'
import { DEFAULT_STATE, PRESETS, computeTripAnalysis } from '../components/farmer/tempMock'
import '../components/farmer/TripSheet.css'

const TABS = [
  { id: 'home', Icon: IconHome },
  { id: 'check', Icon: IconCalculator },
  { id: 'compare', Icon: IconChart },
  { id: 'buyers', Icon: IconUsers },
  { id: 'audit', Icon: IconClipboard, reserved: true },
]

export default function TripSheet() {
  const [activeTab, setActiveTab] = useState('home')
  const [lang, setLang] = useState('en')
  const [activePresetId, setActivePresetId] = useState(PRESETS[0].id)
  const [state, setState] = useState(() => ({ ...DEFAULT_STATE }))
  const [liveRatesMap, setLiveRatesMap] = useState(null)

  const fetchLiveRates = useCallback(() => {
    fetch('/api/mandi/rates?commodity=Onion')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data?.markets) return
        const map = {}
        data.markets.forEach((m) => {
          map[m.market_id] = m
        })
        setLiveRatesMap(map)
      })
      .catch(() => {
        // Keep Demo fallback when backend is offline
      })
  }, [])

  useEffect(() => {
    fetchLiveRates()
  }, [fetchLiveRates])

  const t = COPY[lang]
  const analysis = useMemo(
    () => computeTripAnalysis(state, lang, liveRatesMap),
    [state, lang, liveRatesMap]
  )

  const handleUpdate = (patch) => {
    setActivePresetId(null)
    setState((prev) => ({ ...prev, ...patch }))
  }

  const handleSelectPreset = (preset, jumpToCheck = true) => {
    setActivePresetId(preset.id)
    setState({ ...preset.state })
    if (jumpToCheck) {
      setActiveTab('check')
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }

  const handleJumpLoad = (qty) => {
    setActivePresetId(null)
    setState((prev) => ({ ...prev, qty }))
    setActiveTab('check')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const goTab = (tabId) => {
    setActiveTab(tabId)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <div className="bd-app">
      {/* Global Sticky Frosted Top Navigation Bar */}
      <header className="bd-topbar">
        <div className="bd-topbar-inner">
          <button
            type="button"
            className="bd-brand-btn"
            onClick={() => goTab('home')}
            aria-label="Go to BhavDisha Home"
          >
            <img
              src="/logo-icon.png"
              alt=""
              className="bd-logo-icon"
              draggable="false"
            />
            <img
              src="/logo-name.png"
              alt="BhavDisha भावदिशा"
              className="bd-logo-name"
              draggable="false"
            />
          </button>

          <nav className="bd-nav-tabs" aria-label="Main navigation">
            {TABS.map(({ id, Icon, reserved }) => (
              <button
                key={id}
                type="button"
                className={`bd-tab-btn${activeTab === id ? ' is-active' : ''}${
                  reserved ? ' is-reserved' : ''
                }`}
                aria-current={activeTab === id ? 'page' : undefined}
                onClick={() => goTab(id)}
              >
                <Icon size={15} />
                <span>{t.tabs[id]}</span>
              </button>
            ))}
          </nav>

          <div className="bd-lang-switch" role="group" aria-label="Language switcher">
            <button
              type="button"
              className={`bd-lang-btn${lang === 'en' ? ' is-active' : ''}`}
              onClick={() => setLang('en')}
              aria-pressed={lang === 'en'}
            >
              EN
            </button>
            <button
              type="button"
              className={`bd-lang-btn bd-mr${lang === 'mr' ? ' is-active' : ''}`}
              onClick={() => setLang('mr')}
              aria-pressed={lang === 'mr'}
            >
              मराठी
            </button>
          </div>
        </div>
      </header>

      {/* Active Tab Panel */}
      <main className="bd-main">
        {activeTab === 'home' && (
          <div className="bd-tabpanel">
            <HomeTab
              t={t}
              lang={lang}
              onGoCheck={() => goTab('check')}
              onGoCompare={() => goTab('compare')}
              onSelectPreset={(preset) => handleSelectPreset(preset, true)}
            />
          </div>
        )}

        {activeTab === 'check' && (
          <div className="bd-tabpanel">
            {/* Calm top row with tiny subtle Demo Scenarios dropdown in top-right */}
            <div className="bd-check-top-bar">
              <div>
                <h1 className="bd-section-title" style={{ fontSize: '1.45rem' }}>
                  {t.tabs.check}
                </h1>
              </div>

              <label className="bd-demo-select-wrap" htmlFor="bd-demo-dropdown">
                <select
                  id="bd-demo-dropdown"
                  className="bd-demo-select"
                  value={activePresetId ?? ''}
                  onChange={(e) => {
                    const found = PRESETS.find((p) => p.id === e.target.value)
                    if (found) handleSelectPreset(found, false)
                  }}
                >
                  <option value="" disabled>
                    {t.check.demoDropdownLabel}
                  </option>
                  {PRESETS.map((p) => (
                    <option key={p.id} value={p.id}>
                      {t.check.demoDropdownLabel}: {lang === 'mr' ? p.labelMr : p.labelEn}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="bd-check-grid">
              <InputForm
                state={state}
                analysis={analysis}
                onUpdate={handleUpdate}
                t={t}
                lang={lang}
              />
              <VerdictCard
                analysis={analysis}
                t={t}
                onOpenContacts={() => goTab('buyers')}
                onOpenCompare={() => goTab('compare')}
              />
            </div>
          </div>
        )}

        {activeTab === 'compare' && (
          <div className="bd-tabpanel">
            <CompareGraphsTab
              analysis={analysis}
              state={state}
              t={t}
              lang={lang}
              onToggleSameType={(val) => handleUpdate({ varietyGate: val })}
              onJumpLoad={handleJumpLoad}
            />
          </div>
        )}

        {activeTab === 'buyers' && (
          <div className="bd-tabpanel">
            <BuyersContactsTab analysis={analysis} t={t} lang={lang} />
          </div>
        )}

        {activeTab === 'audit' && (
          <div className="bd-tabpanel">
            <JudgeAuditSlot t={t} lang={lang} analysis={analysis} onRatesUpdated={fetchLiveRates} />
          </div>
        )}
      </main>

      <footer className="bd-footer">
        <button
          type="button"
          className="bd-footer-brand"
          onClick={() => goTab('home')}
          aria-label="Back to BhavDisha Home"
        >
          <span className="bd-footer-logo-badge">
            <img
              src="/logo-icon.png"
              alt=""
              className="bd-footer-logo-icon"
              draggable="false"
            />
          </span>
          <span className="bd-footer-brand-text">
            BhavDisha <span className="bd-footer-brand-dot">·</span>{' '}
            <span className="bd-mr">भावदिशा</span>
          </span>
        </button>
        <p className="bd-footer-note">{t.footerNote}</p>
      </footer>
    </div>
  )
}
