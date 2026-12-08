import { Activity, ArrowRight, ChevronDown, Crosshair, Layers3, MapPin, MoveDiagonal, Settings2, Sprout } from 'lucide-react'
import { Combobox } from './Combobox'

export const overrideFields = {
  temperature: [-30, 60, '°C'], humidity: [0, 100, '%'], rainfall: [0, 20000, 'mm'],
  annual_rainfall: [0, 20000, 'mm'], ph: [0, 14, ''], n: [0, 2000, 'kg/ha'],
  p: [0, 1000, 'kg/ha'], k: [0, 3000, 'kg/ha'], irrigation: [0, 100, '%'],
}
const soilTypes = ['Sandy', 'Loamy', 'Silty', 'Clayey']
const seasons = ['Kharif', 'Rabi', 'Zaid']

function autoValue(field, profile, translate) {
  const value = profile?.conditions?.[field]?.value
  if (value == null) return translate.t('useDefault')
  return String(field === 'irrigation' ? Math.round(value * 100) : Number(value.toFixed(1)))
}

export function Planner({
  i18n, mode, form, states, districts, profile, loading, districtLoading, locating, error,
  onMode, onChange, onState, onDistrict, onOverride, onLocate, onSubmit,
}) {
  const { t } = i18n
  const stateOptions = states.map((state) => ({ value: state, label: i18n.state(state), search: state }))
  const districtOptions = districts.map((place) => ({ value: place.id, label: place.district }))
  const cropOptions = [
    { value: '', label: t('searchCrop') },
    ...(profile?.available_crops ?? []).map((item) => ({ value: item.id, label: i18n.crop(item), search: item.name })),
  ]

  return (
    <form id="planner" className="planner surface" tabIndex={-1} onSubmit={onSubmit}>
      <div className="planner-top">
        <div className="mode-toggle" role="group" aria-label={t('planner')}>
          <button type="button" aria-pressed={mode === 'recommend'} onClick={() => onMode('recommend')}>
            <Sprout size={19} aria-hidden="true" />{t('recommend')}
          </button>
          <button type="button" aria-pressed={mode === 'yield'} onClick={() => onMode('yield')}>
            <Activity size={17} aria-hidden="true" />{t('yield')}
          </button>
        </div>
        <button type="button" className="locate-button" onClick={onLocate} disabled={locating}>
          <Crosshair size={17} aria-hidden="true" />{t(locating ? 'locating' : 'locate')}
        </button>
      </div>
      <div className={`entry-grid ${mode === 'yield' ? 'with-crop' : ''}`}>
        <Combobox label={t('state')} leading={Layers3} options={stateOptions} value={form.state}
          onChange={onState} placeholder={t('searchState')} disabled={!states.length} noOptions={t('noOptions')} />
        <Combobox label={t('district')} leading={MapPin} options={districtOptions} value={form.district}
          onChange={onDistrict} disabled={!form.state || districtLoading}
          placeholder={t(districtLoading ? 'loading' : form.state ? 'searchDistrict' : 'chooseState')} noOptions={t('noOptions')} />
        {mode === 'yield' && (
          <Combobox label={t('crop')} leading={Sprout} options={cropOptions} value={form.crop}
            onChange={(value) => onChange('crop', value)} optional={t('optional')} disabled={!form.district}
            placeholder={t('searchCrop')} noOptions={t('noOptions')} />
        )}
        <div className="control-group">
          <label htmlFor="area">{t('area')} {mode === 'recommend' && <span className="optional">{t('optional')}</span>}</label>
          <div className="control has-icon has-unit">
            <MoveDiagonal className="input-icon" size={17} aria-hidden="true" />
            <input id="area" type="number" min="0" max="1000000" step="any" inputMode="decimal"
              value={form.area} placeholder="0.0" required={mode === 'yield'}
              onChange={(event) => onChange('area', event.target.value)} />
            <span className="input-unit">{t('hectares')}</span>
          </div>
        </div>
        <button className="primary" type="submit" disabled={loading || !states.length}>
          {t('getInsights')}<ArrowRight size={18} aria-hidden="true" />
        </button>
      </div>
      <details className="advanced">
        <summary><Settings2 size={17} aria-hidden="true" />{t('advanced')}<ChevronDown size={16} className="details-chevron" aria-hidden="true" /></summary>
        <div className="advanced-grid">
          <div className="control-group">
            <label htmlFor="season">{t('season')}</label>
            <div className="control">
              <select id="season" value={form.season} onChange={(event) => onChange('season', event.target.value)}>
                <option value="">{t('autoSeason')}{profile?.season && !form.season ? ` · ${t(profile.season)}` : ''}</option>
                {seasons.map((season) => <option key={season} value={season}>{t(season)}</option>)}
              </select>
            </div>
          </div>
          <div className="control-group">
            <label htmlFor="soil-type">{t('soil_type')}</label>
            <div className="control">
              <select id="soil-type" value={form.overrides.soil_type ?? ''} onChange={(event) => onOverride('soil_type', event.target.value)}>
                <option value="">{profile?.conditions.soil_type.value ? t(`soil${profile.conditions.soil_type.value}`) : t('useDefault')}</option>
                {soilTypes.map((type) => <option key={type} value={type}>{t(`soil${type}`)}</option>)}
              </select>
            </div>
          </div>
          {Object.entries(overrideFields).map(([field, [min, max, unit]]) => (
            <div className="control-group" key={field}>
              <label htmlFor={`override-${field}`}>{t(field)}</label>
              <div className={`control ${unit ? 'has-unit' : ''}`}>
                <input id={`override-${field}`} type="number" min={min} max={max} step="any" inputMode="decimal"
                  value={form.overrides[field] ?? ''} placeholder={autoValue(field, profile, i18n)}
                  onChange={(event) => onOverride(field, event.target.value)} />
                {unit && <span className="input-unit">{unit}</span>}
              </div>
            </div>
          ))}
        </div>
      </details>
      {error && <p className="form-error" role="alert">{error}</p>}
    </form>
  )
}
