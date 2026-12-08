import { useState } from 'react'
import { ArrowLeftRight, MapPin, Share2 } from 'lucide-react'
import { Combobox } from './Combobox'
import { withQuery } from './api'
import { useEndpoint } from './useEndpoint'
import { Count } from './MotionDetails'

const emptyPlace = { state: '', district: '' }

function comparisonUrl(settings) {
  const url = new URL(window.location.pathname, window.location.origin)
  const [a, b] = settings.places
  url.search = new URLSearchParams({ view: 'compare', 'state-a': a.state, 'district-a': a.district,
    'state-b': b.state, 'district-b': b.district, crop: settings.crop, season: settings.season, area: settings.area })
  return url.toString()
}

function LocationFields({ value, i18n, states, update }) {
  const { t } = i18n
  const districts = useEndpoint(value.state ? withQuery('/api/districts', { state: value.state }) : null)
  return <div className="compare-location">
    <Combobox label={t('state')} options={states.map((state) => ({ value: state, label: i18n.state(state), search: state }))}
      value={value.state} onChange={(state) => update({ state, district: '' })} placeholder={t('searchState')}
      disabled={!states.length} noOptions={t('noOptions')} />
    <Combobox label={t('district')} options={(districts.data?.districts ?? []).map((district) => ({ value: district.id, label: district.district }))}
      value={value.district} onChange={(district) => update({ ...value, district })} placeholder={t('searchDistrict')}
      disabled={!value.state || districts.loading} noOptions={t('noOptions')} />
  </div>
}

function Snapshot({ location, settings, i18n }) {
  const { t, number } = i18n
  const query = { ...location, crop: settings.crop, season: settings.season || null }
  const result = useEndpoint('/api/predict-yield', { ...query, area: Number(settings.area) })
  const risk = useEndpoint(withQuery('/api/insights/risk', query))
  const forecast = result.data?.predictions[0]
  const profile = result.data?.profile
  if (result.loading) return <p className="empty-card" role="status">{t('loadingInsights')}</p>
  if (!profile) return <p className="empty-card">{t('dataUnavailable')}</p>
  const rows = [
    ['predictedYield', forecast?.yield_t_ha, 't/ha'],
    ['total', forecast?.total_tonnes, 't'],
    ['districtAverage', forecast?.historical_t_ha, 't/ha'],
    ['rainfall', profile.conditions.rainfall.value, 'mm'],
    ['temperature', profile.conditions.temperature.value, '°C'],
    ['ph', profile.conditions.ph.value, ''],
    ['risk', risk.data?.score, '/100'],
  ]
  return <div className="compare-snapshot">
    <h3><MapPin size={17} aria-hidden="true" />{profile.location.district} · {t(profile.season)}</h3>
    <dl>{rows.map(([field, value, unit]) => <div key={field}><dt>{t(field)}</dt><dd>
      {value == null ? t('dataUnavailable') : <><Count value={value} format={(value) => number(value, 2)} /> {unit}</>}
    </dd></div>)}</dl>
  </div>
}

export default function CompareDistricts({ states, i18n, onShare, initial, current }) {
  const { t } = i18n
  const [places, setPlaces] = useState(initial?.places ?? [current?.state && current?.district ? {
    state: current.state, district: current.district,
  } : emptyPlace, emptyPlace])
  const [crop, setCrop] = useState(initial?.crop ?? (current?.crop || 'wheat'))
  const [season, setSeason] = useState(initial?.season ?? '')
  const [area, setArea] = useState(initial?.area ?? (current?.area || '1'))
  const [submitted, setSubmitted] = useState(initial)
  const catalog = useEndpoint('/api/map/catalog')
  const ready = places.every((place) => place.state && place.district) && Number(area) > 0 && Number(area) <= 1000000

  return <section id="compare" className="compare-page" tabIndex={-1}>
    <div className="insight-title">
      <span className="tile-icon"><ArrowLeftRight size={21} aria-hidden="true" /></span>
      <h1>{t('compareDistricts')}</h1>
    </div>
    <form onSubmit={(event) => { event.preventDefault(); if (ready) setSubmitted({ places, crop, season, area }) }}>
      <div className="surface compare-setting">
        <label>{t('crop')}<select value={crop} onChange={(event) => setCrop(event.target.value)} disabled={!catalog.data}>
          {(catalog.data?.crops ?? []).map((item) => <option key={item.id} value={item.id}>{i18n.crop(item)}</option>)}
        </select></label>
        <label>{t('season')}<select value={season} onChange={(event) => setSeason(event.target.value)}>
          <option value="">{t('autoSeason')}</option>
          {['Kharif', 'Rabi', 'Zaid'].map((item) => <option key={item} value={item}>{t(item)}</option>)}
        </select></label>
        <label>{t('area')} ({t('hectares')})<input type="number" min="0" max="1000000" step="any"
          value={area} onChange={(event) => setArea(event.target.value)} required /></label>
        <button className="primary" type="submit" disabled={!ready}>{t('runComparison')}</button>
        {submitted && <button type="button" className="secondary" onClick={() => onShare(comparisonUrl(submitted))}>
          <Share2 size={16} aria-hidden="true" />{t('share')}
        </button>}
      </div>
      <div className="compare-grid">
        {places.map((place, index) => <section className="surface compare-district" key={index}>
          <h2>{t(index === 0 ? 'firstDistrict' : 'secondDistrict')}</h2>
          <LocationFields value={place} i18n={i18n} states={states}
            update={(next) => setPlaces((list) => list.map((item, i) => i === index ? next : item))} />
          {submitted && <Snapshot location={submitted.places[index]} settings={submitted} i18n={i18n} />}
        </section>)}
      </div>
    </form>
  </section>
}
