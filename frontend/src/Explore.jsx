import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { ArrowUpRight, Map, Pause, Play, RotateCcw } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { Combobox } from './Combobox'
import { withQuery } from './api'
import { useEndpoint } from './useEndpoint'

const DistrictMap = lazy(() => import('./DistrictMap'))

export default function Explore({ i18n, onSelect, onOpen, initialCrop }) {
  const { t, number } = i18n
  const reduced = useReducedMotion()
  const catalog = useEndpoint('/api/map/catalog')
  const boundaries = useEndpoint('/api/map/boundaries')
  const [crop, setCrop] = useState(initialCrop || 'wheat')
  const [yearIndex, setYearIndex] = useState(null)
  const [level, setLevel] = useState('district')
  const [speed, setSpeed] = useState(1)
  const [playing, setPlaying] = useState(false)
  const [place, setPlace] = useState(null)
  const [reset, setReset] = useState(0)
  const years = catalog.data?.years ?? []
  const index = Math.min(yearIndex ?? years.length - 1, years.length - 1)
  const year = years[index]
  const effectiveCrop = catalog.data?.crops.find((item) => item.id === crop)?.id ?? catalog.data?.crops[0]?.id
  const observed = useEndpoint(year && effectiveCrop ? withQuery('/api/map/yields', { year, crop: effectiveCrop, level }) : null)
  const current = observed.data ?? (playing && observed.loading && observed.previous?.crop.id === effectiveCrop ? observed.previous : null)
  const districtValue = current?.districts?.[place?.id]
  const districtOptions = useMemo(() => (catalog.data?.districts ?? []).map((district) => ({
    value: district.id, label: `${district.district} · ${i18n.state(district.state)}`, search: district.state,
  })).sort((a, b) => a.label.localeCompare(b.label)), [catalog.data, i18n])
  const leaderboard = current?.leaders ?? []
  const maximum = Math.max(0.001, ...leaderboard.map((row) => row.yield_t_ha))

  useEffect(() => {
    if (!playing || observed.loading || !years.length) return
    if (index >= years.length - 1) {
      setPlaying(false)
      return
    }
    const timer = setTimeout(() => setYearIndex(index + 1), 950 / speed)
    return () => clearTimeout(timer)
  }, [playing, speed, index, years.length, observed.loading])

  function select(district) {
    setPlace(district)
    onSelect(district)
  }

  function togglePlay() {
    if (playing) return setPlaying(false)
    if (index >= years.length - 1) setYearIndex(0)
    setPlaying(true)
  }

  return (
    <section id="explore" className="explorer" aria-labelledby="map-title" tabIndex={-1}>
      <div className="insight-title">
        <span className="tile-icon"><Map aria-hidden="true" size={24} /></span>
        <div><h1 id="map-title">{t('districtMap')}</h1><p>{t('exploreIntro')}</p></div>
      </div>
      {catalog.error && <p className="notice">{t('dataUnavailable')}</p>}
      <div className="surface explorer-toolbar">
        <label>{t('crop')}<select value={effectiveCrop ?? ''} disabled={!effectiveCrop}
          onChange={(event) => { setCrop(event.target.value); setPlaying(false) }}>
          {catalog.data?.crops.map((item) => <option key={item.id} value={item.id}>{i18n.crop(item)}</option>)}
        </select></label>
        <Combobox label={t('district')} options={districtOptions} value={place?.id ?? ''}
          onChange={(id) => select(catalog.data.districts.find((item) => item.id === id))} disabled={!districtOptions.length}
          placeholder={t('searchDistrict')} noOptions={t('noOptions')} />
        <button className="secondary" type="button" onClick={() => setReset((value) => value + 1)}>
          <RotateCcw size={17} aria-hidden="true" />{t('resetMap')}
        </button>
      </div>
      <div className="surface time-machine">
        <div className="time-heading">
          <h2>{t('timeMachine')}</h2>
          <span className="year-pill">{current?.year ?? year ?? '—'}</span>
        </div>
        <div className="time-controls">
          <button type="button" className="primary" onClick={togglePlay} disabled={!years.length}>
            {playing ? <Pause size={18} aria-hidden="true" /> : <Play size={18} aria-hidden="true" />}
            {t(playing ? 'pause' : 'play')}
          </button>
          <label className="year-range">{t('reportingYear')}
            <input type="range" min="0" max={Math.max(0, years.length - 1)} value={Math.max(0, index)}
              aria-valuetext={year?.toString()} onChange={(event) => { setPlaying(false); setYearIndex(Number(event.target.value)) }} />
            <span>{years[0]}<b>{year}</b>{years.at(-1)}</span>
          </label>
          <label>{t('speed')}<select value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
            <option value="1">1×</option><option value="2">2×</option>
          </select></label>
        </div>
      </div>
      <div className="explorer-grid">
        <section className="surface map-card">
          <Suspense fallback={<div className="district-map skeleton" aria-hidden="true" />}>
            {boundaries.data ? <DistrictMap boundaries={boundaries.data} year={current} selection={place}
              onSelect={select} reset={reset} i18n={i18n} /> : boundaries.loading
              ? <div className="district-map skeleton" aria-hidden="true" /> : <p className="empty-card">{t('dataUnavailable')}</p>}
          </Suspense>
          <div className="map-legend">
            <span>{t('yieldPerHectare')}</span><span className="swatches" aria-hidden="true" />
            {current?.scale && <b>0–{number(current.scale, 1)}+ t/ha</b>}
            <span className="no-data-legend">{t('dataUnavailable')}</span>
            {boundaries.data?.source && <a href={boundaries.data.source} target="_blank" rel="noreferrer">{t('boundarySource')}</a>}
          </div>
          <div className="map-bottom">
            {place && <div><strong>{place.district}, {i18n.state(place.state)}</strong>
              <p className="muted">{districtValue ? `${number(districtValue.yield_t_ha, 2)} t/ha · ${number(districtValue.area_ha, 0)} ha · ${number(districtValue.production_t, 0)} t` : t('dataUnavailable')}</p></div>}
            {place && <button type="button" className="secondary" onClick={() => onOpen(place)}>
              {t('openPlanner')}<ArrowUpRight size={15} aria-hidden="true" />
            </button>}
            {!place && <p className="muted">{t('cropYearNote')}</p>}
          </div>
        </section>
        <section className="surface leaderboard">
          <div className="time-heading">
            <h3>{t('yieldPerHectare')}</h3>
            <label><span className="sr-only">{t('rankingLevel')}</span>
              <select value={level} onChange={(event) => { setPlaying(false); setLevel(event.target.value) }}>
                <option value="district">{t('byDistrict')}</option><option value="state">{t('byState')}</option>
              </select>
            </label>
          </div>
          <ol key={level}>
            <AnimatePresence initial={false}>
              {leaderboard.map((row) => <motion.li key={row.id} layout={!reduced} initial={reduced ? false : { opacity: 0 }} animate={{ opacity: 1 }}
                exit={{ opacity: reduced ? 1 : 0 }} transition={{ duration: reduced ? 0 : 0.28 }}>
                <div><span>{level === 'state' ? i18n.state(row.name) : row.name}</span>
                  <strong>{number(row.yield_t_ha, 2)} t/ha</strong></div>
                <div className="score-track" aria-hidden="true">
                  <motion.i animate={{ width: `${100 * row.yield_t_ha / maximum}%` }} transition={{ duration: reduced ? 0 : 0.32 }} />
                </div>
              </motion.li>)}
            </AnimatePresence>
          </ol>
          {!leaderboard.length && !observed.loading && <p className="empty-card">{t('dataUnavailable')}</p>}
          {current?.source_url && <a className="quiet-link" href={current.source_url} target="_blank" rel="noreferrer">{t('linkSources')}</a>}
        </section>
      </div>
    </section>
  )
}
