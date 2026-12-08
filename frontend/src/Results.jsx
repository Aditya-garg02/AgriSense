import { lazy, Suspense, useState } from 'react'
import { LayoutGroup, motion, useReducedMotion } from 'framer-motion'
import {
  Activity, ArrowDown, ArrowRight, ArrowUp, CalendarDays, ChevronDown, CloudRain, Download, Droplet,
  Bookmark, FlaskConical, Info, MapPin, Share2, Sprout, Star, Thermometer, Waves, Wheat,
} from 'lucide-react'
import { TrendChart } from './Charts'
import { Count } from './MotionDetails'

const DistrictInsights = lazy(() => import('./DistrictInsights'))

const conditions = [
  ['season', CalendarDays, ['season']],
  ['temperature', Thermometer, ['temperature']],
  ['rainfall', CloudRain, ['rainfall']],
  ['humidity', Droplet, ['humidity']],
  ['ph', FlaskConical, ['ph']],
  ['npk', Sprout, ['n', 'p', 'k']],
  ['soil_type', Wheat, ['soil_type']],
  ['irrigation', Waves, ['irrigation']],
]

function conditionValue(i18n, key, values) {
  const { t, number } = i18n
  const value = values[0].value
  if (key === 'npk' && values.some((item) => item.value != null)) {
    return `${values.map((item) => item.value == null ? '–' : number(item.value, 0)).join(' / ')} kg/ha`
  }
  if (value == null) return t('valueMissing')
  if (key === 'soil_type') return t(`soil${value}`)
  if (key === 'season') return t(value)
  if (key === 'irrigation') return `${number(value * 100, 0)}%`
  return `${number(value, key === 'rainfall' ? 0 : 1)}${values[0].unit ? ` ${values[0].unit}` : ''}`
}

function Conditions({ profile, i18n }) {
  const { t } = i18n
  return (
    <section className="surface condition-card" data-pdf-break>
      <h3>{t('conditions')}</h3>
      <div className="conditions-grid">
        {conditions.map(([label, Icon, fields]) => {
          const values = fields.map((field) => profile.conditions[field])
          const badge = values.every((item) => item.value == null) ? 'unavailable'
            : values.some((item) => item.estimated) ? 'estimated'
              : values.some((item) => item.method === 'override') ? 'overridden' : null
          return (
            <div className="condition" key={label}>
              <div className="condition-top"><Icon size={17} aria-hidden="true" /><span>{t(label)}</span>
                <details className="condition-info" data-export-ignore>
                  <summary aria-label={`${t(label)} · ${t('sources')}`}><Info size={15} aria-hidden="true" /></summary>
                  <div className="condition-tooltip">
                    {Array.from(new Set(values.map((item) => [item.source, item.reference].filter(Boolean).join(' · '))))
                      .map((source) => <p key={source}>{source}</p>)}
                  </div>
                </details>
              </div>
              <strong>{conditionValue(i18n, label, values)}</strong>
              {badge && <span className={`badge badge-${badge}`}>{t(badge)}</span>}
            </div>
          )
        })}
      </div>
    </section>
  )
}

const reasonLabels = {
  optimal: 'reasonOptimal', tolerated: 'reasonTolerated', outside: 'reasonOutside', irrigation: 'reasonIrrigation',
}
const reasonUnits = { temperature: '°C', annual_rainfall: 'mm', ph: '' }

function CropReasons({ item, i18n }) {
  const { t, number } = i18n
  return (
    <ul className="crop-reasons">
      {item.explanations.map((reason) => {
        const unit = reasonUnits[reason.field]
        return (
          <li key={reason.field}>
            {t(reason.field)} {number(reason.value)} {unit} {t(reasonLabels[reason.status])}
            {reason.status === 'optimal' && ` (${number(reason.optimal_min)}–${number(reason.optimal_max)}${unit ? ` ${unit}` : ''})`}.
          </li>
        )
      })}
    </ul>
  )
}

function SowingWindow({ item, i18n }) {
  const { t, month } = i18n
  const { start_month: start, end_month: end, source, scope } = item.sowing_window
  return (
    <a className="sowing-window" href={source} target="_blank" rel="noreferrer">
      <CalendarDays size={16} aria-hidden="true" />{t('sowing')} · {month(start)}{start !== end && `–${month(end)}`}
      <span title={t(scope === 'state_crop' ? 'stateWindow' : 'indicative')}>ⓘ</span>
    </a>
  )
}

function CropRecommendations({ matches, i18n, onDetail }) {
  const { t, crop, number } = i18n
  const [first, ...alternatives] = matches
  return (
    <div className="dashboard-grid">
      <motion.section className="top-crop" layoutId={`crop-${first.crop.id}`} data-pdf-break>
        <div className="top-crop-head">
          <div>
            <span className="top-crop-label"><Sprout size={16} aria-hidden="true" />{t('topCrop')}</span>
            <h3>{crop(first.crop)} <span className="hero-crop-icon" aria-hidden="true">{first.crop.icon}</span></h3>
          </div>
          <span className="confidence-ring" role="img" title={t('confidenceHelp')}
            aria-label={`${t('confidence')} ${number(first.confidence_pct)}%`}
            style={{ '--score': `${first.confidence_pct}%` }}>
            <span><Count value={first.confidence_pct} format={number} /><small>%</small></span>
          </span>
        </div>
        <SowingWindow item={first} i18n={i18n} />
        <div className="top-reasons"><h4>{t('whyCrop')}</h4><CropReasons item={first} i18n={i18n} /></div>
        <button type="button" className="top-detail" onClick={() => onDetail(first.crop.id)} data-export-ignore>
          {t('cropDetails')}<ArrowRight size={15} aria-hidden="true" />
        </button>
      </motion.section>
      <section className="surface ranked-card" data-pdf-break>
        <h3>{t('alternatives')}</h3>
        {!alternatives.length && <p className="muted">{t('noAlternatives')}</p>}
        {alternatives.map((item) => (
          <details className="ranked-item pdf-detail" key={item.crop.id}>
            <summary>
              <span className="crop-icon" aria-hidden="true">{item.crop.icon}</span>
              <span className="ranked-name">{crop(item.crop)}<span className="score-track" aria-hidden="true">
                <i style={{ width: `${item.confidence_pct}%` }} />
              </span></span>
              <b title={t('confidenceHelp')}><Count value={item.confidence_pct} format={number} />%</b><ChevronDown size={15} aria-hidden="true" />
            </summary>
            <SowingWindow item={item} i18n={i18n} /><CropReasons item={item} i18n={i18n} />
            <button type="button" className="quiet-link" onClick={() => onDetail(item.crop.id)} data-export-ignore>
              {t('cropDetails')}<ArrowRight size={15} aria-hidden="true" />
            </button>
          </details>
        ))}
      </section>
    </div>
  )
}

function Revenue({ prediction, i18n, value, onChange }) {
  const { t, currency } = i18n
  const price = Number(value)
  const revenue = value !== '' && Number.isFinite(price) && price >= 0 ? prediction.total_tonnes * price * 10 : null
  return (
    <section className="surface revenue-card" data-pdf-break>
      <h3>{t('estimate')}</h3>
      <strong><Count value={revenue} format={currency} /></strong>
      <label htmlFor="price-per-quintal">{t('rate')}</label>
      <div className="control price-input">
        <span aria-hidden="true">₹</span>
        <input id="price-per-quintal" type="number" min="0" max="10000000" step="any" inputMode="decimal"
          value={value} placeholder={t('manualPrice')}
          onChange={(event) => {
            if (!event.target.value || (Number(event.target.value) >= 0 && Number(event.target.value) <= 10000000)) {
              onChange(event.target.value)
            }
          }} />
      </div>
      {prediction.price && Number(value) === prediction.price.inr_per_quintal
        ? <a className="quiet-link" href={prediction.price.source} target="_blank" rel="noreferrer">
          {t('msp')} {prediction.price.marketing_season}<ArrowRight size={13} aria-hidden="true" />
        </a>
        : revenue == null && <p className="muted">{t('priceMissing')}</p>}
    </section>
  )
}

function Compare({ prediction, i18n }) {
  const { t, number } = i18n
  const comparisons = [[t('predicted'), prediction.yield_t_ha], [t('districtAverage'), prediction.historical_t_ha]]
  const max = Math.max(0.01, ...comparisons.map(([, value]) => value ?? 0))
  return (
    <section className="surface comparison-card" data-pdf-break>
      <h3>{t('compare')}</h3>
      {comparisons.map(([label, value]) => (
        <div className="comparison-row" key={label}>
          <span>{label}</span><strong>{value == null ? t('valueMissing') : `${number(value, 2)} t/ha`}</strong>
          <div className="score-track" aria-hidden="true"><i style={{ width: `${100 * (value ?? 0) / max}%` }} /></div>
        </div>
      ))}
    </section>
  )
}

function YieldForecasts({ predictions, profile, i18n, onDetail, selected, onSelection }) {
  const { t, crop, number } = i18n
  const [prices, setPrices] = useState({})
  const prediction = predictions.find((item) => item.crop.id === selected) ?? predictions[0]
  const key = prediction.crop.id
  const price = prices[key] ?? prediction.price?.inr_per_quintal ?? ''
  const interval = prediction.interval
  const marker = 100 * (prediction.yield_t_ha - interval.lower_t_ha) / (interval.upper_t_ha - interval.lower_t_ha || 1)
  return (
    <>
      {predictions.length > 1 && <div className="forecast-tabs" role="group" aria-label={t('forecast')} data-export-ignore>
        {predictions.map((item) => (
          <button key={item.crop.id} type="button" aria-pressed={key === item.crop.id} onClick={() => onSelection(item.crop.id)}>
            <span aria-hidden="true">{item.crop.icon}</span>{crop(item.crop)}
          </button>
        ))}
      </div>}
      <div className="dashboard-grid yield-grid">
        <motion.section className="top-crop forecast-card" layoutId={`crop-${prediction.crop.id}`} data-pdf-break>
          <span className="top-crop-label"><Activity size={16} aria-hidden="true" />{t('predictedYield')} · {crop(prediction.crop)}</span>
          <h3><Count value={prediction.yield_t_ha} format={(value) => number(value, 2)} /> <small>t/ha</small></h3>
          {prediction.season !== profile.season && <p className="year-round">{t('yearRound')}</p>}
          <div className="interval" title={`${number(interval.coverage * 100)}% ${t('interval')}`}>
            <p>{number(interval.coverage * 100)}% {t('interval')}</p>
            <div className="range-track" aria-hidden="true"><i style={{ left: `clamp(0px, ${marker}%, 100%)` }} /></div>
            <div className="range-values"><span>{number(interval.lower_t_ha, 2)} t/ha</span>
              <span>{number(interval.upper_t_ha, 2)} t/ha</span></div>
          </div>
          <div className="forecast-facts">
            <div><span>{t('total')}</span><b><Count value={prediction.total_tonnes} format={(value) => number(value, 2)} /> t</b></div>
            <div><span>{t('areaUsed')}</span><b>{number(prediction.area_ha, 2)} {t('hectares')}</b></div>
          </div>
          <button type="button" className="top-detail" onClick={() => onDetail(prediction.crop.id)} data-export-ignore>
            {t('cropDetails')}<ArrowRight size={15} aria-hidden="true" />
          </button>
        </motion.section>
        <Revenue prediction={prediction} i18n={i18n} value={price}
          onChange={(value) => setPrices((rates) => ({ ...rates, [key]: value }))} />
      </div>
      <div className="dashboard-grid">
        <TrendChart prediction={prediction} i18n={i18n} />
        <Compare prediction={prediction} i18n={i18n} />
      </div>
      <details className="surface explanation-card pdf-detail" data-pdf-break>
        <summary><Sprout size={20} aria-hidden="true" /><h3>{t('whyYield')}</h3><ChevronDown size={17} className="details-chevron" aria-hidden="true" /></summary>
        <p className="muted">{t('explanation')}</p>
        <ul className="contributions">
          {prediction.shap.map(({ feature, direction }) => (
            <li key={feature}><strong>{t(feature)}</strong>
              <span className={direction}>{direction === 'increased' ? <ArrowUp size={15} aria-hidden="true" />
                : direction === 'decreased' ? <ArrowDown size={15} aria-hidden="true" /> : null}{t(direction)}</span>
            </li>
          ))}
        </ul>
      </details>
    </>
  )
}

export default function Results({ data, mode, form, i18n, resultRef, downloading, onDownload, onShare, onDistrict,
  favourite, onFavourite, onSave }) {
  const { t } = i18n
  const profile = data.profile
  const hasCrops = Boolean(data.recommendations?.length)
  const hasYield = Boolean(data.predictions?.length)
  const reduced = useReducedMotion()
  const [detailCrop, setDetailCrop] = useState('')
  const options = Array.from(new Map([
    ...(data.recommendations ?? []).map((item) => item.crop),
    ...(data.predictions ?? []).map((item) => item.crop),
    ...profile.available_crops,
  ].map((item) => [item.id, item])).values())
  const initialCrop = data.predictions?.[0]?.crop.id ?? data.recommendations?.[0]?.crop.id
  const [selected, setSelected] = useState(initialCrop ?? profile.available_crops[0]?.id ?? '')
  const detail = options.find((item) => item.id === detailCrop)
  const chosen = detail ?? options.find((item) => item.id === selected)
  function showDetail(crop) {
    setDetailCrop(crop)
    if (crop) setSelected(crop)
    requestAnimationFrame(() => resultRef.current?.scrollIntoView({ block: 'start' }))
  }
  async function downloadReport() {
    if (!detailCrop) return onDownload()
    setDetailCrop('')
    try {
      await onDownload()
    } finally {
      setDetailCrop((current) => current || detailCrop)
    }
  }
  return (
    <LayoutGroup id={profile.location.id}>
    <article className="results" ref={resultRef} aria-labelledby="result-title">
      <div className="surface report-summary" data-export-ignore>
        <span><MapPin size={15} aria-hidden="true" />{i18n.state(profile.location.state)} · {profile.location.district}</span>
        <strong>{chosen && `${i18n.crop(chosen)} · `}{t(profile.season)}</strong>
        <button type="button" className="secondary favourite-button" aria-pressed={favourite}
          onClick={() => onFavourite(profile.location)}>
          <Star size={16} aria-hidden="true" />{t(favourite ? 'removeFavourite' : 'addFavourite')}
        </button>
      </div>
      <header className="results-heading" data-pdf-break>
        <div>
          <p className="result-meta"><MapPin size={15} aria-hidden="true" />{i18n.state(profile.location.state)} · {t(profile.season)} {profile.year}</p>
          <h2 id="result-title">{profile.location.district}
            {detail && ` · ${i18n.crop(detail)}`}</h2>
        </div>
        {(hasCrops || hasYield) && <div className="result-actions" data-export-ignore>
          <button type="button" className="secondary" onClick={onSave}><Bookmark size={17} aria-hidden="true" />{t('saveReport')}</button>
          <button type="button" className="secondary" onClick={onShare}><Share2 size={17} aria-hidden="true" />{t('share')}</button>
          <button type="button" className="secondary" disabled={downloading} onClick={downloadReport}>
            <Download size={17} aria-hidden="true" />{t(downloading ? 'downloading' : 'download')}
          </button>
        </div>}
      </header>
      {data.notice && <p className="notice" role="status"><Info size={18} aria-hidden="true" />{t(data.notice)}</p>}
      {data.unavailable_crops?.length > 0 && (
        <p className="notice"><Info size={18} aria-hidden="true" />
          {t('incompletePredictions')} · {data.unavailable_crops.map(i18n.crop).join(', ')}
        </p>
      )}
      {detailCrop ? <motion.section className="top-crop crop-detail-banner" layoutId={`crop-${detailCrop}`}
        transition={{ duration: reduced ? 0 : 0.48 }} data-pdf-break>
        <h3>{detail && i18n.crop(detail)}</h3>
        <button type="button" className="top-detail" onClick={() => showDetail('')} data-export-ignore>{t('backToResults')}</button>
      </motion.section> : <>
        {hasCrops && mode === 'recommend' && <CropRecommendations matches={data.recommendations} i18n={i18n} onDetail={showDetail} />}
        {hasYield && mode === 'yield' && <YieldForecasts predictions={data.predictions} profile={profile} i18n={i18n}
          onDetail={showDetail} selected={selected} onSelection={setSelected} />}
        <Conditions profile={profile} i18n={i18n} />
      </>}
      <Suspense fallback={<div className="skeleton surface" aria-label={t('loadingInsights')} />}>
        <DistrictInsights profile={profile} options={options} initialCrop={selected} form={form}
          detailCrop={detailCrop} onDetail={showDetail} onSelection={setSelected} onDistrict={onDistrict} i18n={i18n} />
      </Suspense>
    </article>
    </LayoutGroup>
  )
}
