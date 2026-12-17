const recentKey = 'agrisense.recent.v1'
const apiOrigin = (import.meta.env.VITE_API_ORIGIN ?? '').replace(/\/+$/, '')

export const emptyForm = { state: '', district: '', districtName: '', area: '', crop: '', season: '', overrides: {} }

export async function request(path, { body, signal } = {}) {
  const url = path.startsWith('https://') ? path : `${apiOrigin}${path}`
  const response = await fetch(url, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal,
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}))
    const error = new Error(problem.error?.message ?? 'Request failed')
    error.code = problem.error?.code ?? 'error'
    error.fields = problem.error?.fields ?? []
    throw error
  }
  return response.json()
}

export function withQuery(path, values) {
  const params = new URLSearchParams(Object.entries(values).filter(([, value]) => value))
  return `${path}?${params}`
}

export function availableStorage(key, fallback) {
  try {
    return window.localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

export function saveStorage(key, value) {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // In private browser contexts the app still works without persistence.
  }
}

export function readRecent() {
  try {
    const recent = JSON.parse(availableStorage(recentKey, '[]'))
    return Array.isArray(recent) ? recent.filter((item) => item?.form?.state && item?.form?.district).slice(0, 6) : []
  } catch {
    return []
  }
}

export function addRecent(mode, form, previous) {
  const id = JSON.stringify([mode, form.state, form.district, form.crop, form.area, form.season])
  const recent = [{ id, mode, form }, ...previous.filter((item) => item.id !== id)].slice(0, 6)
  saveStorage(recentKey, JSON.stringify(recent))
  return recent
}

export function linkFor(mode, form) {
  const url = new URL(window.location.pathname, window.location.origin)
  url.search = new URLSearchParams({
    mode, state: form.state, district: form.district, name: form.districtName,
    area: form.area, crop: form.crop, season: form.season,
  })
  if (Object.keys(form.overrides).length) url.searchParams.set('field', JSON.stringify(form.overrides))
  return url.toString()
}

export function readShared() {
  const query = new URLSearchParams(window.location.search)
  if (!query.get('state') || !query.get('district')) return null
  const mode = query.get('mode') === 'yield' ? 'yield' : 'recommend'
  let overrides = {}
  try {
    const values = JSON.parse(query.get('field') ?? '{}')
    if (values && typeof values === 'object' && !Array.isArray(values)) {
      overrides = Object.fromEntries(Object.entries(values).slice(0, 10)
        .filter(([, value]) => ['string', 'number'].includes(typeof value)))
    }
  } catch {
    // Malformed optional overrides do not prevent filling the location.
  }
  return {
    mode,
    form: {
      state: query.get('state').slice(0, 100), district: query.get('district').slice(0, 100),
      districtName: (query.get('name') ?? '').slice(0, 100), area: query.get('area') ?? '',
      crop: (query.get('crop') ?? '').slice(0, 80), season: query.get('season') ?? '', overrides,
    },
  }
}

export function readComparison() {
  const query = new URLSearchParams(window.location.search)
  if (query.get('view') !== 'compare') return null
  const places = ['a', 'b'].map((key) => ({ state: query.get(`state-${key}`) || '', district: query.get(`district-${key}`) || '' }))
  if (!places.every((place) => place.state && place.district)) return null
  return {
    places, crop: query.get('crop') || 'wheat',
    season: ['Kharif', 'Rabi', 'Zaid'].includes(query.get('season')) ? query.get('season') : '',
    area: Number(query.get('area')) > 0 && Number(query.get('area')) <= 1000000 ? query.get('area') : '1',
  }
}
