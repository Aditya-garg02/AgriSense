import { lazy, Suspense, useMemo, useState } from 'react'
import { motion, useReducedMotion } from 'framer-motion'
import { Activity, ArrowUpRight, CalendarDays, Cloud, CloudFog, CloudRain, FlaskConical,
  GitCompareArrows, MapPin, RotateCcw, Sprout, Sun, TrendingUp, Wallet } from 'lucide-react'
import { withQuery } from './api'
import { useEndpoint } from './useEndpoint'
import { Count, Reveal } from './MotionDetails'

const WeatherNormals = lazy(() => import('./InsightCharts').then((charts) => ({ default: charts.WeatherNormals })))
const Sparkline = lazy(() => import('./InsightCharts').then((charts) => ({ default: charts.Sparkline })))
const gaugeArc = 'M 7,54 A 43,43 0 0 1 93,54'
const bandColors = ['#bf9469', '#9cba77', '#8ca5c5']
const forecastFields = {
  weather_code: 'code',
  temperature_2m_min: 'minimum_c',
  temperature_2m_max: 'maximum_c',
  precipitation_sum: 'rain_mm',
  precipitation_probability_max: 'rain_probability',
}

function Panel({ title, icon: Icon, className = '', id, children }) {
  return <Reveal id={id} className={`surface insight-card ${className}`} order={title.length}>
    <div className="section-heading"><span className="tile-icon"><Icon size={20} aria-hidden="true" /></span><h3>{title}</h3></div>
    {children}
  </Reveal>
}

function Empty({ i18n }) {
  return <p className="muted empty-card">{i18n.t('dataUnavailable')}</p>
}

function Pending({ i18n, size = '' }) {
  return <div className={`insight-skeleton ${size}`} role="status">
    <span className="sr-only">{i18n.t('loadingInsights')}</span><i /><i /><i />
  </div>
}

function Source({ url, i18n, children }) {
  return url && <a className="quiet-link" href={url} target="_blank" rel="noreferrer">
    {children ?? i18n.t('linkSources')}<ArrowUpRight size={13} aria-hidden="true" />
  </a>
}

function Climate({ result, i18n }) {
  const { t, number, month } = i18n
  const data = result.data
  const anomaly = data?.anomaly
  const word = anomaly?.percent > 0.05 ? 'aboveNormal' : anomaly?.percent < -0.05 ? 'belowNormal' : 'matchesNormal'
  return <Panel title={t('climate')} icon={CloudRain} className="insight-wide">
    {result.loading ? <Pending i18n={i18n} size="plot" /> : !data?.monthly.length ? <Empty i18n={i18n} /> : <>
      <div className="insight-meta">
        <span>{t('climatePeriod')} · {data.start_year}–{data.end_year}</span>
        <strong className="season-tag">{t(data.season)}</strong>
      </div>
      <Suspense fallback={<Pending i18n={i18n} size="plot" />}><WeatherNormals data={data} i18n={i18n} /></Suspense>
      <div className="anomaly">
        <strong>{t('rainfallAnomaly')}</strong>
        {anomaly ? <><span className={`signal signal-${anomaly.band}`}>
          {Math.abs(anomaly.percent) >= 0.05 && `${number(Math.abs(anomaly.percent))}% `}{t(word)}
        </span><small>{t('normalPeriod')} · {anomaly.months.map(month).join(', ')} {anomaly.year}
          {' · '}{number(anomaly.observed_mm, 0)} / {number(anomaly.normal_mm, 0)} mm</small></> :
          <span className="muted">{t('dataUnavailable')}</span>}
      </div>
    </>}
  </Panel>
}

function browserForecast(daily, source) {
  const days = (daily?.time ?? []).slice(0, 7).map((date, index) => ({
    date,
    ...Object.fromEntries(Object.entries(forecastFields).map(([field, key]) => [key, daily[field]?.[index] ?? null])),
  }))
  const rain = days.find((day) => day.rain_mm >= 15 && day.rain_mm <= 2000)
  const hot = days.find((day) => day.maximum_c >= 38 && day.maximum_c <= 70)
  let advice = null
  if (rain) {
    advice = { code: 'delay_before_rain', date: rain.date }
  } else if (hot) {
    advice = { code: 'heat_check', date: hot.date }
  } else if (days.length && days.every((day) => day.rain_mm !== null)) {
    advice = { code: 'check_field_moisture' }
  }
  return { ...source, days, advice }
}

function Weather({ result, location, i18n }) {
  const { t, number, month } = i18n
  const { latitude, longitude } = location
  const fallbackUrl = result.data?.retry_in_browser && Number.isFinite(latitude) && Number.isFinite(longitude)
    ? withQuery('https://api.open-meteo.com/v1/forecast', {
      latitude, longitude, daily: Object.keys(forecastFields).join(','), forecast_days: 7, timezone: 'Asia/Kolkata',
    }) : null
  const fallback = useEndpoint(fallbackUrl)
  const data = fallback.data?.daily ? browserForecast(fallback.data.daily, result.data) : result.data
  function dayLabel(date) {
    const [, m, day] = date.split('-')
    return `${Number(day)} ${month(Number(m))}`
  }
  return <Panel title={t('weather')} icon={Sun} className="insight-wide">
    {result.loading || fallback.loading ? <Pending i18n={i18n} /> : !data?.days.length ? <Empty i18n={i18n} /> : <>
      <div className="forecast-days">
        {data.days.map((day) => {
          const [Icon, label] = day.code === 0 ? [Sun, 'conditionsClear'] : day.code >= 51 ? [CloudRain, 'conditionsRainy']
            : day.code >= 45 ? [CloudFog, 'conditionsMist'] : [Cloud, 'conditionsCloudy']
          return <div className="forecast-day" key={day.date}>
            <b>{dayLabel(day.date)}</b>{day.code == null ? <span className="muted">—</span> : <Icon size={22} role="img" aria-label={t(label)} />}
            <span>{day.maximum_c == null || day.minimum_c == null ? '—' : `${number(day.minimum_c, 0)}° / ${number(day.maximum_c, 0)}°`}</span>
            <small>{day.rain_mm == null ? t('dataUnavailable') : `${number(day.rain_mm)} mm`}</small>
          </div>
        })}
      </div>
      {data.advice && <div className="advice"><strong>{t('sowingAdvice')}</strong>
        <p>{data.advice.date && `${dayLabel(data.advice.date)} · `}{t(data.advice.code)}</p></div>}
      <Source url={data.source_url} i18n={i18n}>{data.source}</Source>
    </>}
  </Panel>
}

function Calendar({ result, i18n }) {
  const { t, month } = i18n
  const reduced = useReducedMotion()
  const months = Array.from({ length: 12 }, (_, index) => index + 1)
  const data = result.data
  const string = data?.today.split('-')
  const today = string ? (Number(string[1]) - 1 + (Number(string[2]) - 1) / 31) * 100 / 12 : 0
  const stageName = (stage) => t(stage === 'sowing' ? 'stage_sowing' : stage)
  return <Panel title={t('calendar')} icon={CalendarDays}>
    {result.loading ? <Pending i18n={i18n} /> : !data?.stages.length ? <Empty i18n={i18n} /> : <>
      <div className="calendar-rows" aria-label={t('calendar')}>
        <div className="calendar-row"><span />
          <div className="calendar-months" aria-hidden="true">{months.map((value) => <span key={value}>{month(value)}</span>)}</div>
        </div>
        {data.stages.map(({ stage, start, end }) => {
          const parts = start > end ? [[start, 12], [1, end]] : [[start, end]]
          return <div className="calendar-row" key={stage} aria-label={`${stageName(stage)} · ${month(start)}–${month(end)}`}>
            <span>{stageName(stage)}<span className="sr-only"> {month(start)}–{month(end)}</span></span>
            <div className="calendar-track" aria-hidden="true">
              {parts.map(([left, right]) => <motion.i className={stage} key={left}
                style={{ left: `${(left - 1) * 100 / 12}%` }}
                initial={reduced ? false : { scaleX: 0 }} animate={{ scaleX: 1, width: `${(right - left + 1) * 100 / 12}%` }}
                transition={{ duration: reduced ? 0 : 0.38 }} />)}
              <b className="today-marker" style={{ left: `${today}%` }} title={t('todayMarker')} />
            </div>
          </div>
        })}
      </div>
      <p className="muted">{t('today')} · {Number(string[2])} {month(Number(string[1]))}</p>
      <Source url={data.source_url} i18n={i18n}>{t(data.scope === 'state_crop' ? 'stateWindow' : 'indicative')}</Source>
    </>}
  </Panel>
}

function Gauge({ value, max = 100, label, tone = '', i18n, bands }) {
  const reduced = useReducedMotion()
  const ratio = value == null ? 0 : Math.max(0, Math.min(1, value / max))
  const boundaries = bands && [0, ...bands.map((limit) => 100 * limit / max), 100]
  const formatted = value == null ? i18n.t('dataUnavailable') : i18n.number(value, 2)
  const stroke = tone === 'risk-high' ? '#a34033' : ['risk-mid', 'soil-low'].includes(tone) ? '#9c502d' : '#155432'
  return <div className={`data-gauge ${tone}`} role="img" aria-label={`${label} ${formatted}`}>
    <svg viewBox="0 0 100 61" aria-hidden="true" fill="none" strokeLinecap="round">
      {boundaries ? bandColors.map((color, index) => <path key={color} d={gaugeArc} pathLength="100"
        fill="none" stroke={color} strokeWidth="8" strokeLinecap="butt"
        strokeDasharray={`${boundaries[index + 1] - boundaries[index] - 1.25} 100`} strokeDashoffset={-boundaries[index]} />)
        : <path className="gauge-rail" d={gaugeArc} fill="none" stroke="#d8e1d2" strokeWidth="8" />}
      {ratio > 0 && <motion.path className="gauge-stroke" d={gaugeArc} fill="none" stroke={stroke} strokeWidth={bands ? 3.5 : 8}
        initial={reduced ? false : { pathLength: 0 }} animate={{ pathLength: ratio }} transition={{ duration: reduced ? 0 : 0.48 }} />}
    </svg>
    <strong><Count value={value} format={(number) => i18n.number(number, 2)} /></strong>
  </div>
}

function Risk({ result, i18n }) {
  const { t, number } = i18n
  const data = result.data
  const tone = data?.score >= 55 ? 'risk-high' : data?.score >= 30 ? 'risk-mid' : 'risk-low'
  return <Panel title={t('risk')} icon={Activity}>
    {result.loading ? <Pending i18n={i18n} /> : !data ? <Empty i18n={i18n} /> : <>
      <Gauge value={data.score} label={t('riskScale')} i18n={i18n} tone={tone} />
      {data.score == null && <Empty i18n={i18n} />}
      <dl className="risk-metrics">
        <div><dt>{t('observations')}</dt><dd>{number(data.observations, 0)}</dd></div>
        {data.volatility_pct != null && <div><dt>{t('volatility')}</dt><dd>{number(data.volatility_pct)}%</dd></div>}
      </dl>
      {data.failure_years?.length > 0 && <p className="muted">{t('lowHarvestYears')} · {data.failure_years.join(', ')}</p>}
      <ul className="plain-list">{data.reasons.map((reason) => <li key={reason}>{t(reason)}</li>)}</ul>
    </>}
  </Panel>
}

function Soil({ result, i18n }) {
  const { t } = i18n
  const data = result.data
  const lowNutrients = data?.metrics.filter((row) => ['n', 'p', 'k'].includes(row.field) && row.band === 'low') ?? []
  return <Panel title={t('soilCard')} icon={FlaskConical} className="insight-wide">
    {result.loading ? <Pending i18n={i18n} /> : !data ? <Empty i18n={i18n} /> : <>
      <div className="soil-gauges">{data.metrics.map((row) => <div key={row.field}>
        <b>{t(row.field)}</b>
        <Gauge value={row.value} max={row.maximum} label={t(row.field)} i18n={i18n} tone={`soil-${row.band}`}
          bands={[row.low_threshold, row.high_threshold]} />
        <span className="muted">{row.value == null ? t('dataUnavailable') : `${row.unit ?? ''} ${t(row.band)}`}</span>
        {row.estimated && <span className="badge" title={row.reference}>{t('estimated')}</span>}
      </div>)}</div>
      <div className="advice"><strong>{t('fertilizer')}</strong>
        {data.fertilizer ? <><p>N {data.fertilizer.n} · P₂O₅ {data.fertilizer.p2o5} · K₂O {data.fertilizer.k2o} kg/ha</p>
          {lowNutrients.length > 0 && <p>{t('lowDistrictNutrients')} · {lowNutrients.map((row) => t(row.field)).join(', ')}</p>}
          <p className="muted">{t('soilDoseNote')}</p><Source url={data.fertilizer.source_url} i18n={i18n} /></> : <Empty i18n={i18n} />}
      </div>
      <Source url={data.rating_source_url} i18n={i18n}>{t('ratingSource')}</Source>
    </>}
  </Panel>
}

function Price({ result, crop, i18n, cost, setCost, onCrop, options }) {
  const { t, number, currency } = i18n
  const costs = cost === '' ? null : Number(cost)
  const rows = (result.data?.crops ?? []).map((row) => ({ ...row, profit:
    costs != null && row.gross_per_ha != null ? row.gross_per_ha - costs : null }))
    .sort((a, b) => (b.profit ?? -Infinity) - (a.profit ?? -Infinity))
  const active = rows.find((row) => row.crop.id === crop)
  const price = active?.price
  return <Panel title={t('profit')} icon={Wallet} className="insight-wide">
    <label className="insight-input">{t('plantingCost')}<input type="number" min="0" max="10000000" step="any"
      value={cost} onChange={(event) => {
        const value = event.target.value
        if (value === '' || (Number(value) >= 0 && Number(value) <= 10000000)) setCost(value)
      }} /></label>
    <p className="muted">{t('costNote')}</p>
    {result.loading ? <Pending i18n={i18n} /> : !rows.length ? <Empty i18n={i18n} /> : <>
      {costs == null && <p className="muted">{t('costRequired')}</p>}
      <div className="table-scroll insight-table"><table>
        <caption className="sr-only">{t('profit')}</caption>
        <thead><tr><th scope="col">{t('crop')}</th><th scope="col">{t('grossPerHa')}</th><th scope="col">{t('netPerHa')}</th></tr></thead>
        <tbody>{rows.map((row) => <tr key={row.crop.id} className={row.crop.id === crop ? 'selected-price' : ''}>
          <th scope="row">{options.some((item) => item.id === row.crop.id)
            ? <button type="button" className="quiet-link" onClick={() => onCrop(row.crop.id)}>{i18n.crop(row.crop)}</button>
            : i18n.crop(row.crop)}</th>
          <td>{row.gross_per_ha == null ? t('dataUnavailable') : <Count value={row.gross_per_ha} format={currency} />}</td>
          <td>{costs != null && row.profit == null ? t('dataUnavailable') : <Count value={row.profit} format={currency} />}</td>
        </tr>)}</tbody>
      </table></div>
      {price && <Source url={price.source_url} i18n={i18n}>
        {price.kind === 'mandi' ? t('mandi') : t('msp')} · ₹{number(price.inr_per_quintal)} / q · {price.month ?? price.marketing_season}
      </Source>}
      <div className="spark-heading"><strong>{t('mandiTrend')}</strong></div>
      <Suspense fallback={<Pending i18n={i18n} />}><Sparkline data={active?.trend ?? []} field="inr_per_quintal"
        label={t('mandiTrend')} i18n={i18n} format={currency} /></Suspense>
      {active?.trend?.some((row) => row.inr_per_quintal != null) && <Source url={active.trend_source_url} i18n={i18n} />}
    </>}
  </Panel>
}

function Similar({ result, i18n, onDistrict }) {
  const { t, number } = i18n
  return <Panel title={t('similar')} icon={MapPin} className="insight-wide">
    <p className="muted">{t('peerNote')}</p>
    {result.loading ? <Pending i18n={i18n} /> : !result.data?.districts.length ? <Empty i18n={i18n} /> :
      <div className="peer-grid">{result.data.districts.map((item) => <div className="peer" key={item.id}>
        <button type="button" className="quiet-link" onClick={() => onDistrict?.(item)}>
          {item.district}<ArrowUpRight size={15} aria-hidden="true" /></button>
        <p className="muted">{i18n.state(item.state)}</p>
        {item.crops.length ? <ul className="plain-list">{item.crops.map((row) => <li key={row.crop.id} title={`${number(row.vs_national, 2)}× ${t('peerRatio')}`}>
          {i18n.crop(row.crop)} <b>{number(row.yield_t_ha, 2)} t/ha</b></li>)}</ul> : <Empty i18n={i18n} />}
      </div>)}</div>}
  </Panel>
}

function Simulator({ base, crop, i18n }) {
  const { t, number } = i18n
  const reduced = useReducedMotion()
  const [rain, setRain] = useState(0)
  const [heat, setHeat] = useState(0)
  const [irrigation, setIrrigation] = useState('')
  const result = useEndpoint(crop ? '/api/insights/simulate' : null, {
    ...base, crop, rainfall_change_pct: rain, temperature_change_c: heat, irrigated: irrigation === '' ? null : irrigation === 'yes',
  }, 280)
  const data = result.data ?? (result.previous?.crop.id === crop && result.loading ? result.previous : null)
  const forecasts = data?.scenario && [['baseline', data.baseline.yield_t_ha], ['scenario', data.scenario.yield_t_ha]]
  const maximum = forecasts ? Math.max(0.01, ...forecasts.map(([, value]) => value)) : 1
  return <Panel title={t('simulator')} icon={GitCompareArrows} id="what-if" className="insight-wide">
    <div className="scenario-controls">
      <label>{t('scenarioRain')} <strong>{rain > 0 && '+'}{rain}%</strong>
        <input type="range" min="-30" max="30" step="1" value={rain}
          onChange={(event) => setRain(Number(event.target.value))} /></label>
      <label>{t('scenarioHeat')} <strong>+{number(heat)} °C</strong>
        <input type="range" min="0" max="3" step="0.1" value={heat} onChange={(event) => setHeat(Number(event.target.value))} /></label>
      <label>{t('scenarioIrrigation')}<select value={irrigation} onChange={(event) => setIrrigation(event.target.value)}>
        <option value="">{t('useDefault')}</option><option value="yes">{t('yes')}</option><option value="no">{t('no')}</option>
      </select></label>
    </div>
    {forecasts ? <div className="scenario-bars" aria-busy={result.loading}>
      {forecasts.map(([label, value]) => <div className="comparison-row" key={label}>
        <span>{t(label)}</span><strong><Count value={value} format={(amount) => number(amount, 2)} /> t/ha</strong>
        <div className="score-track" aria-hidden="true"><motion.i animate={{ width: `${100 * value / maximum}%` }}
          transition={{ duration: reduced ? 0 : 0.32 }} /></div>
      </div>)}
      <p className="muted">{t('difference')} · {number(data.scenario.yield_t_ha - data.baseline.yield_t_ha, 2)} t/ha</p>
    </div> : result.loading ? <Pending i18n={i18n} /> : <Empty i18n={i18n} />}
    <p className="muted">{t('simNote')}</p>
  </Panel>
}

function Rotation({ base, crop, options, i18n }) {
  const { t, number } = i18n
  const [explicit, setExplicit] = useState('')
  const previous = explicit || crop
  const result = useEndpoint(previous ? '/api/insights/rotation' : null, { ...base, previous_crop: previous })
  return <Panel title={t('rotation')} icon={RotateCcw}>
    <label className="insight-input">{t('previousCrop')}
      <select value={previous} onChange={(event) => setExplicit(event.target.value)}>
        {options.map((option) => <option key={option.id} value={option.id}>{i18n.crop(option)}</option>)}
      </select>
    </label>
    {result.loading ? <Pending i18n={i18n} /> : !result.data?.recommendations.length ? <Empty i18n={i18n} /> : <>
      <p className="muted">{t('nextSeason')} · {t(result.data.season)}</p>
      <ul className="rotation-list">{result.data.recommendations.map((item) => <li key={item.crop.id}>
        <b>{i18n.crop(item.crop)} · {number(item.confidence_pct)}%</b><span>{t(item.reason)}</span>
      </li>)}</ul>
      <Source url={result.data.source_url} i18n={i18n} />
    </>}
  </Panel>
}

export default function DistrictInsights({ profile, options, initialCrop, form, i18n, onDistrict, onDetail, detailCrop, onSelection }) {
  const { t } = i18n
  const [cost, setCost] = useState('')
  const crop = detailCrop || initialCrop || options[0]?.id
  const { location, season } = profile
  const query = useMemo(() => ({ state: location.state, district: location.id, season }), [location, season])
  const cropQuery = { ...query, crop }
  const base = useMemo(() => ({
    ...query, area: form?.area ? Number(form.area) : null,
    overrides: Object.fromEntries(Object.entries(form?.overrides ?? {}).map(([field, value]) =>
      [field, field === 'soil_type' ? value : Number(value) / (field === 'irrigation' ? 100 : 1)])),
  }), [query, form])
  const climate = useEndpoint(withQuery('/api/insights/climate', query))
  const weather = useEndpoint(withQuery('/api/insights/weather', query))
  const calendar = useEndpoint(crop ? withQuery('/api/insights/calendar', cropQuery) : null)
  const soil = useEndpoint(crop ? withQuery('/api/insights/soil', cropQuery) : null)
  const risk = useEndpoint(crop ? withQuery('/api/insights/risk', cropQuery) : null)
  const profit = useEndpoint(crop ? '/api/insights/profit' : null, { ...base, crop })
  const similar = useEndpoint(withQuery('/api/insights/similar', query))
  const ndvi = useEndpoint(withQuery('/api/insights/ndvi', query), undefined, 600)
  const allCrops = useEndpoint('/api/map/catalog')

  return <section className="insights" aria-label={t('districtInsights')}>
    <div className="insight-heading" data-pdf-break>
      <h2>{t(detailCrop ? 'cropDetails' : 'districtInsights')}</h2>
      {options.length > 0 && <label>{t('insightCrop')}
        <select value={crop} onChange={(event) => {
          onSelection(event.target.value)
          if (detailCrop) onDetail?.(event.target.value)
        }}>
          {options.map((option) => <option key={option.id} value={option.id}>{i18n.crop(option)}</option>)}
        </select></label>}
    </div>
    <div className="insight-grid">
      <Climate result={climate} i18n={i18n} />
      <Weather result={weather} location={location} i18n={i18n} />
      <Calendar result={calendar} i18n={i18n} />
      <Risk result={risk} i18n={i18n} />
      <Soil result={soil} i18n={i18n} />
      <Price result={profit} crop={crop} i18n={i18n} cost={cost} setCost={setCost} options={options} onCrop={(id) => {
        onSelection(id)
        if (detailCrop) onDetail?.(id)
      }} />
      <Simulator base={base} crop={crop} i18n={i18n} />
      <Rotation base={base} crop={crop} options={allCrops.data?.crops ?? options} i18n={i18n} />
      <Similar result={similar} i18n={i18n} onDistrict={onDistrict} />
      {ndvi.data?.points.length > 0 && <Panel title={t('ndvi')} icon={TrendingUp}>
        <Suspense fallback={<Pending i18n={i18n} />}><Sparkline data={ndvi.data.points} field="ndvi" label={t('ndviScope')}
          i18n={i18n} format={(value) => i18n.number(value, 3)} /></Suspense>
        <Source url={ndvi.data.source_url} i18n={i18n} />
      </Panel>}
    </div>
  </section>
}
