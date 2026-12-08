import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { AnimatePresence, LayoutGroup, MotionConfig, motion, useReducedMotion } from 'framer-motion'
import { ArrowUpRight, CloudRain, FlaskConical, Globe2, History, Moon, Sprout, Star, Sun, Wheat, X } from 'lucide-react'
import '@fontsource-variable/inter'
import '@fontsource-variable/noto-sans-devanagari'
import './styles.css'
import './insights.css'
import { addRecent, availableStorage, emptyForm, linkFor, readComparison, readRecent, readShared, request, saveStorage, withQuery } from './api'
import { localize } from './i18n'
import { Planner } from './Planner'
import { ClimateSky, CropPlant } from './MotionDetails'
import { useEndpoint } from './useEndpoint'
import { changeFavourite, readFavourites, readReports, saveReport } from './saved'

const Results = lazy(() => import('./Results'))
const Explore = lazy(() => import('./Explore'))
const CompareDistricts = lazy(() => import('./CompareDistricts'))
const sources = [
  ['dataClimate', 'dataClimateText', CloudRain, 'https://power.larc.nasa.gov/docs/services/api/temporal/monthly/'],
  ['dataSoil', 'dataSoilText', FlaskConical, 'https://doi.org/10.5281/zenodo.24269013'],
  ['dataHarvest', 'dataHarvestText', Wheat, 'https://ckandev.indiadataportal.com/dataset/area-production-yield-apy'],
]

function DataSources({ i18n, compact }) {
  const { t } = i18n
  return (
    <section id="sources" className={`sources ${compact ? 'sources-compact' : ''}`}>
      <h2>{t('sources')}</h2>
      <div className="source-grid">
        {sources.map(([label, description, Icon, url]) => (
          <a className="surface source-card" href={url} target="_blank" rel="noreferrer" key={label}>
            <span className="tile-icon"><Icon size={21} aria-hidden="true" /></span>
            <div><h3>{t(label)}</h3><p>{t(description)}</p></div>
            <ArrowUpRight className="source-arrow" size={16} aria-hidden="true" />
          </a>
        ))}
      </div>
    </section>
  )
}

function RecentSearches({ i18n, items, onSelect }) {
  const { t } = i18n
  return (
    <section className="recent">
      <h2><History size={19} aria-hidden="true" />{t('recent')}</h2>
      <div>
        {items.map((item) => (
          <button key={item.id} type="button" onClick={() => onSelect(item)}>
            <strong>{item.form.districtName}</strong><span>{t(item.mode)} · {i18n.state(item.form.state)}</span>
          </button>
        ))}
      </div>
    </section>
  )
}

function Loading({ t, i18n, stages }) {
  return (
    <div className="loading" role="status">
      <div className="loading-text">{i18n ? <CropPlant stages={stages} i18n={i18n} /> : <Sprout size={19} aria-hidden="true" />}
        {t('finding')}</div>
      <div className="loading-rail" aria-hidden="true"><i /></div>
      <div className="dashboard-grid" aria-hidden="true">
        <div className="skeleton surface report-skeleton"><i /><i /><i /></div>
        <div className="skeleton surface report-skeleton"><i /><i /><i /><i /></div>
      </div>
    </div>
  )
}

function SavedItems({ favourites, reports, i18n, onDistrict, onReport }) {
  const { t } = i18n
  return <>
    {favourites.length > 0 && <section className="recent">
      <h2><Star size={19} aria-hidden="true" />{t('favourites')}</h2>
      <div>{favourites.map((place) => <button type="button" key={place.id} onClick={() => onDistrict(place)}>
        <strong>{place.district}</strong><span>{i18n.state(place.state)}</span>
      </button>)}</div>
    </section>}
    {reports.length > 0 && <section className="recent">
      <h2><History size={19} aria-hidden="true" />{t('pastReports')}</h2>
      <div>{reports.map((report) => <button type="button" key={report.id} onClick={() => onReport(report)}>
        <strong>{report.data.profile.location.district}</strong>
        <span>{t(report.mode)} · {t(report.data.profile.season)} {report.data.profile.year}</span>
      </button>)}</div>
    </section>}
  </>
}

function App() {
  const shared = useMemo(readShared, [])
  const initialComparison = useMemo(readComparison, [])
  const reducedMotion = useReducedMotion()
  const [language, setLanguage] = useState(() => availableStorage('agrisense.lang', 'en') === 'hi' ? 'hi' : 'en')
  const [theme, setTheme] = useState(() => availableStorage('agrisense.theme',
    window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const [mode, setMode] = useState(shared?.mode ?? 'recommend')
  const [view, setView] = useState(initialComparison ? 'compare' : 'planner')
  const [form, setForm] = useState(shared?.form ?? emptyForm)
  const [states, setStates] = useState([])
  const [districtList, setDistrictList] = useState({ state: '', districts: [] })
  const [listRetry, setListRetry] = useState(0)
  const [profile, setProfile] = useState(null)
  const [recent, setRecent] = useState(readRecent)
  const [favourites, setFavourites] = useState(readFavourites)
  const [reports, setReports] = useState(readReports)
  const [loading, setLoading] = useState(false)
  const [locating, setLocating] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [downloading, setDownloading] = useState(false)
  const [toast, setToast] = useState('')
  const [shareLink, setShareLink] = useState('')
  const resultRef = useRef(null)
  const resultsAnchor = useRef(null)
  const activeRequest = useRef(null)
  const sharedStarted = useRef(false)
  const i18n = useMemo(() => localize(language), [language])
  const { t } = i18n
  const districtLoading = Boolean(form.state && districtList.state !== form.state)
  const districts = districtLoading ? [] : districtList.districts
  const loadingCalendar = useEndpoint(loading && form.crop && form.district ? withQuery('/api/insights/calendar', {
    state: form.state, district: form.district, crop: form.crop, season: form.season,
  }) : null)
  const route = { initial: reducedMotion ? false : { opacity: 0, y: 5 }, animate: { opacity: 1, y: 0 },
    transition: { duration: reducedMotion ? 0 : 0.31 } }

  useEffect(() => {
    document.documentElement.lang = language
    saveStorage('agrisense.lang', language)
  }, [language])

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    saveStorage('agrisense.theme', theme)
  }, [theme])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 4200)
    return () => clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    const controller = new AbortController()
    request('/api/states', { signal: controller.signal })
      .then((data) => setStates(data.states))
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.code ?? 'error') })
    return () => controller.abort()
  }, [listRetry])

  useEffect(() => {
    if (!form.state) return
    const controller = new AbortController()
    request(withQuery('/api/districts', { state: form.state }), { signal: controller.signal })
      .then((data) => setDistrictList({ state: form.state, districts: data.districts }))
      .catch((failure) => {
        if (!controller.signal.aborted) {
          setDistrictList({ state: form.state, districts: [] })
          setError(failure.code ?? 'error')
        }
      })
    return () => controller.abort()
  }, [form.state, listRetry])

  useEffect(() => {
    setProfile(null)
    if (!form.state || !form.district) return
    const controller = new AbortController()
    request(withQuery('/api/district-profile', { state: form.state, district: form.district, season: form.season }),
      { signal: controller.signal })
      .then(setProfile)
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.code ?? 'error') })
    return () => controller.abort()
  }, [form.state, form.district, form.season, listRetry])

  useEffect(() => {
    if (shared && states.length && !sharedStarted.current) {
      sharedStarted.current = true
      submit(shared.mode, shared.form)
    }
  }, [shared, states.length])

  function stopRequest() {
    activeRequest.current?.abort()
    setLoading(false)
  }

  function edit(field, value) {
    stopRequest()
    setError(null)
    setForm((current) => ({ ...current, [field]: value, ...(field === 'season' && { crop: '' }) }))
  }

  function changeState(state) {
    if (state === form.state) return
    stopRequest()
    setError(null)
    setForm((current) => ({ ...current, state, district: '', districtName: '', crop: '' }))
  }

  function changeDistrict(district) {
    if (district === form.district) return
    stopRequest()
    setError(null)
    setForm((current) => ({ ...current, district, crop: '',
      districtName: districts.find((item) => item.id === district)?.district ?? '' }))
  }

  function override(field, value) {
    stopRequest()
    setError(null)
    setForm((current) => {
      const next = { ...current.overrides }
      if (value === '') delete next[field]
      else next[field] = value
      return { ...current, overrides: next }
    })
  }

  function changeMode(next) {
    if (next === mode) return
    stopRequest()
    setResult(null)
    setError(null)
    setMode(next)
  }

  function navigate(next) {
    setView(next)
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  function selectPlace(place, open = false) {
    stopRequest()
    setError(null)
    setResult(null)
    setForm((current) => ({ ...current, state: place.state, district: place.id, districtName: place.district, crop: '' }))
    if (open) navigate('planner')
  }

  async function submit(kind, input) {
    stopRequest()
    setError(null)
    if (!input.state || !input.district) {
      setError('choosePlace')
      return
    }
    const area = input.area === '' ? null : Number(input.area)
    if ((kind === 'yield' && area == null) || (area != null && (!Number.isFinite(area) || area <= 0 || area > 1000000))) {
      setError('areaError')
      return
    }
    const overrides = Object.fromEntries(Object.entries(input.overrides).map(([field, value]) =>
      [field, field === 'soil_type' ? value : Number(value) / (field === 'irrigation' ? 100 : 1)]))
    const body = {
      state: input.state, district: input.district, area, season: input.season || null, overrides,
      ...(kind === 'yield' && { crop: input.crop || null }),
    }
    const controller = new AbortController()
    activeRequest.current = controller
    setLoading(true)
    setResult(null)
    try {
      const data = await request(kind === 'yield' ? '/api/predict-yield' : '/api/recommend', { body, signal: controller.signal })
      if (controller.signal.aborted) return
      const exact = { ...input, districtName: data.profile.location.district }
      setResult({ data, mode: kind, form: exact, id: Date.now() })
      if (data.recommendations?.length || data.predictions?.length) {
        setRecent((previous) => addRecent(kind, exact, previous))
      }
      requestAnimationFrame(() => {
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
        resultsAnchor.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
      })
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.code ?? 'error')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  async function locate() {
    if (!navigator.geolocation) {
      setError('locationUnavailable')
      return
    }
    setLocating(true)
    setError(null)
    try {
      const position = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
        resolve, reject, { timeout: 12000, maximumAge: 60000 },
      ))
      const { latitude, longitude } = position.coords
      const place = await request('/api/locate', { body: { latitude, longitude } })
      stopRequest()
      setForm((current) => ({ ...current, state: place.state, district: place.id, districtName: place.district, crop: '' }))
    } catch (failure) {
      setError(typeof failure.code === 'string' ? failure.code : failure.code === 1 ? 'locationDenied' : 'locationUnavailable')
    } finally {
      setLocating(false)
    }
  }

  async function share(url) {
    try {
      await navigator.clipboard.writeText(url)
      setToast('copied')
    } catch {
      setShareLink(url)
    }
  }

  async function download() {
    const report = resultRef.current
    const district = result.form.districtName
    setDownloading(true)
    try {
      const { saveResultPdf } = await import('./export')
      await saveResultPdf(report, district)
    } catch (failure) {
      console.error('PDF export failed', failure)
      setToast('downloadError')
    } finally {
      setDownloading(false)
    }
  }

  return (
    <MotionConfig reducedMotion="user" transition={{ duration: reducedMotion ? 0 : 0.32 }}>
      <a href={`#${view}`} className="skip">{t('skip')}</a>
      <header className="site-header">
        <div className="shell navigation">
          <a href="#" className="wordmark" aria-label="AgriSense"><span><Sprout size={24} strokeWidth={2.3} aria-hidden="true" /></span>AgriSense</a>
          <nav className="project-tabs" aria-label="AgriSense">
            <LayoutGroup id="site-navigation">
              {[['planner', 'planner'], ['explore', 'explore'], ['compare', 'compareDistricts']].map(([page, label]) => (
                <button key={page} type="button" aria-current={view === page ? 'page' : undefined} onClick={() => navigate(page)}>
                  {t(label)}{view === page && <motion.i aria-hidden="true" layoutId={reducedMotion ? undefined : 'active-page'}
                    transition={{ duration: reducedMotion ? 0 : 0.28 }} />}
                </button>
              ))}
            </LayoutGroup>
          </nav>
          <div className="nav-actions">
            <button className="language" type="button" onClick={() => setLanguage(language === 'en' ? 'hi' : 'en')}>
              <Globe2 size={17} aria-hidden="true" />
              <span lang={language === 'en' ? 'hi' : 'en'}>{language === 'en' ? 'हिन्दी' : 'English'}</span>
              <span className="sr-only">{t('switchLanguage')}</span>
            </button>
            <button className="theme" type="button" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              title={t(theme === 'dark' ? 'light' : 'dark')} aria-label={t(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={19} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>
      </header>
      {view === 'planner' && <div className="hero">
        <ClimateSky conditions={profile?.conditions} />
        <div className="shell hero-content">
          <h1>{t('heroFirst')}<br /><em>{t('heroSecond')}</em></h1>
          <p>{t('heroDescription')}</p>
        </div>
      </div>}
      {view === 'explore' ? <motion.main className="shell" key="explore" {...route}>
        <Suspense fallback={<Loading t={t} />}>
          <Explore i18n={i18n} initialCrop={form.crop} onSelect={selectPlace} onOpen={(place) => selectPlace(place, true)} />
        </Suspense>
      </motion.main> : view === 'compare' ? <motion.main className="shell" key="compare" {...route}>
        <Suspense fallback={<Loading t={t} />}>
          <CompareDistricts states={states} i18n={i18n} current={form} initial={initialComparison} onShare={share} />
        </Suspense>
      </motion.main> : <motion.main className="shell" key="planner" {...route}>
        <Planner i18n={i18n} mode={mode} form={form} states={states} districts={districts} profile={profile}
          loading={loading} districtLoading={districtLoading} locating={locating} error={error ? t(error) : null}
          onMode={changeMode} onChange={edit} onState={changeState} onDistrict={changeDistrict}
          onOverride={override} onLocate={locate} onSubmit={(event) => { event.preventDefault(); submit(mode, form) }} />
        {(error === 'error' || (error && !states.length)) && <button className="secondary retry" type="button"
          onClick={() => {
            setError(null)
            setDistrictList({ state: '', districts: [] })
            setListRetry((value) => value + 1)
          }}>{t('retry')}</button>}
        <div ref={resultsAnchor} className="results-anchor" aria-live="polite">
          <AnimatePresence mode="wait">
            {loading ? <motion.div key="loading" {...route} exit={{ opacity: reducedMotion ? 1 : 0 }}>
              <Loading t={t} i18n={i18n} stages={loadingCalendar.data?.stages} />
            </motion.div>
              : result && <motion.div key={result.id} {...route} className="prediction-arrival">
                <Suspense fallback={<Loading t={t} />}>
                  <Results data={result.data} mode={result.mode} form={result.form} i18n={i18n} resultRef={resultRef}
                    onDistrict={(place) => selectPlace(place, true)}
                    favourite={favourites.some((place) => place.id === result.data.profile.location.id)}
                    onFavourite={(place) => setFavourites((places) => changeFavourite(place, places))}
                    onSave={() => { setReports((entries) => saveReport(result, entries)); setToast('reportSaved') }}
                    downloading={downloading} onDownload={download} onShare={() => share(linkFor(result.mode, result.form))} />
                </Suspense>
              </motion.div>}
          </AnimatePresence>
        </div>
        {!!recent.length && <RecentSearches items={recent} i18n={i18n} onSelect={(item) => {
          setMode(item.mode)
          setForm(item.form)
          submit(item.mode, item.form)
        }} />}
        <SavedItems favourites={favourites} reports={reports} i18n={i18n} onDistrict={selectPlace}
          onReport={(report) => {
            stopRequest()
            setError(null)
            setMode(report.mode)
            setForm(report.form)
            setResult(report)
            requestAnimationFrame(() => resultsAnchor.current?.scrollIntoView({ block: 'start' }))
          }} />
        <DataSources i18n={i18n} compact={Boolean(result)} />
      </motion.main>}
      <footer className="site-footer"><div className="shell"><Sprout size={17} aria-hidden="true" />AgriSense</div></footer>
      {toast && <div className="toast" role="status">{t(toast)}</div>}
      {shareLink && <div className="toast share-panel" role="status">
        <label htmlFor="share-url">{t('shareLink')}</label>
        <button type="button" onClick={() => setShareLink('')} aria-label={t('close')}><X size={18} aria-hidden="true" /></button>
        <input id="share-url" value={shareLink} readOnly onFocus={(event) => event.target.select()} />
      </div>}
    </MotionConfig>
  )
}

createRoot(document.getElementById('root')).render(<App />)
