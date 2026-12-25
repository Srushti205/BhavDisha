import { PRESETS } from './tempMock'

const TONE_DOT = {
  forest: '#1E401C',
  olive: '#527328',
  ochre: '#C88A2B',
  terra: '#B84A39',
}

export default function PresetBar({ activePresetId, onSelectPreset, lang, label }) {
  return (
    <div className="bd-preset-strip" role="tablist" aria-label={label}>
      <span className="bd-preset-strip-label">{label}</span>
      {PRESETS.map((preset) => {
        const isActive = preset.id === activePresetId
        return (
          <button
            key={preset.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            className={`bd-preset-pill${isActive ? ' is-active' : ''}`}
            onClick={() => onSelectPreset(preset)}
          >
            <span
              className="bd-demo-dot"
              style={{
                width: 7,
                height: 7,
                backgroundColor:
                  isActive && preset.tone === 'forest'
                    ? '#D7E6C4'
                    : TONE_DOT[preset.tone] || '#527328',
              }}
              aria-hidden="true"
            />
            <span>{lang === 'mr' ? preset.labelMr : preset.labelEn}</span>
          </button>
        )
      })}
    </div>
  )
}
