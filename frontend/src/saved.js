import { availableStorage, saveStorage } from './api'

const placesKey = 'agrisense.favourites.v1'
const reportsKey = 'agrisense.reports.v1'

function readList(key) {
  try {
    const entries = JSON.parse(availableStorage(key, '[]'))
    return Array.isArray(entries) ? entries : []
  } catch {
    return []
  }
}

export function readFavourites() {
  return readList(placesKey).filter((place) => place?.id && place?.state && place?.district)
}

export function changeFavourite(place, places) {
  const next = places.some((item) => item.id === place.id)
    ? places.filter((item) => item.id !== place.id) : [place, ...places].slice(0, 20)
  saveStorage(placesKey, JSON.stringify(next))
  return next
}

export function readReports() {
  return readList(reportsKey).filter((entry) => entry?.data?.profile?.location && entry?.form?.district)
}

export function saveReport(report, history) {
  const next = [report, ...history.filter((entry) => entry.id !== report.id)].slice(0, 6)
  saveStorage(reportsKey, JSON.stringify(next))
  return next
}
