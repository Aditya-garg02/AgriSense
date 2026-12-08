import { useEffect, useRef } from 'react'
import { useReducedMotion } from 'framer-motion'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

export const scaleColors = ['#dceeca', '#b2d882', '#77ba5d', '#36854d', '#135034']
export const noColor = '#c4ccc2'

function tooltip(place, value, i18n) {
  const title = document.createElement('strong')
  title.textContent = `${place.district}, ${i18n.state(place.state)}`
  const element = document.createElement('div')
  element.className = 'district-tooltip'
  element.append(title)
  const rows = value ? [
    `${i18n.t('yieldPerHectare')} · ${i18n.number(value.yield_t_ha, 2)} t/ha`,
    `${i18n.t('observedArea')} · ${i18n.number(value.area_ha, 0)} ha`,
    `${i18n.t('observedProduction')} · ${i18n.number(value.production_t, 0)} t`,
  ] : [i18n.t('dataUnavailable')]
  for (const row of rows) {
    const line = document.createElement('span')
    line.textContent = row
    element.append(line)
  }
  return element
}

export default function DistrictMap({ boundaries, year, selection, onSelect, reset, i18n }) {
  const element = useRef(null)
  const ref = useRef(null)
  const handler = useRef(onSelect)
  const selected = useRef(selection)
  handler.current = onSelect
  selected.current = selection
  const reduced = useReducedMotion()

  useEffect(() => {
    const map = L.map(element.current, { zoomControl: false, scrollWheelZoom: false, attributionControl: false,
      minZoom: 3, maxZoom: 12, keyboard: true, zoomSnap: 0.25, zoomDelta: 0.75 })
    L.control.zoom({ zoomInTitle: i18n.t('zoomIn'), zoomOutTitle: i18n.t('zoomOut') }).addTo(map)
    const shapes = new Map()
    const layer = L.geoJSON(boundaries, {
      style: { color: '#566f5c', weight: 0.65, fillColor: noColor, fillOpacity: 1 },
      onEachFeature(feature, path) {
        const place = feature.properties
        shapes.set(place.id, path)
        path.bindTooltip(() => tooltip(place, null, i18n), { sticky: true, opacity: 1 })
        path.on('click', () => handler.current(place))
        path.on('mouseover', () => path.setStyle({ weight: 1.8, color: '#142e22' }))
        path.on('mouseout', () => {
          if (selected.current?.id !== place.id) path.setStyle({ weight: 0.65, color: '#566f5c' })
        })
      },
    }).addTo(map)
    const bounds = layer.getBounds()
    map.fitBounds(bounds, { padding: [12, 12], animate: false })
    ref.current = { map, shapes, bounds }
    const keyboard = [...shapes.entries()].sort(([, a], [, b]) =>
      a.feature.properties.district.localeCompare(b.feature.properties.district))
    keyboard.forEach(([, path], index) => {
      const svg = path.getElement()
      if (!svg) return
      svg.setAttribute('role', 'button')
      svg.setAttribute('tabindex', index === 0 ? '0' : '-1')
      svg.setAttribute('aria-label', `${path.feature.properties.district}, ${path.feature.properties.state}`)
      svg.addEventListener('focus', () => { path.openTooltip(path.getBounds().getCenter()) })
      svg.addEventListener('blur', () => path.closeTooltip())
      svg.addEventListener('keydown', (event) => {
        const direction = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
        if (direction) {
          event.preventDefault()
          event.stopPropagation()
          const next = keyboard[(index + direction + keyboard.length) % keyboard.length][1]
          next.getElement().setAttribute('tabindex', '0')
          svg.setAttribute('tabindex', '-1')
          map.panInsideBounds(next.getBounds(), { animate: !reduced, duration: 0.4 })
          next.getElement().focus({ preventScroll: true })
        } else if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault()
          event.stopPropagation()
          handler.current(path.feature.properties)
        }
      })
    })
    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }))
    observer.observe(element.current)
    return () => { observer.disconnect(); map.remove(); ref.current = null }
  }, [boundaries, i18n, reduced])

  useEffect(() => {
    for (const [id, path] of ref.current?.shapes ?? []) {
      const value = year?.districts[id]
      const ratio = value && year.scale > 0 ? Math.min(1, value.yield_t_ha / year.scale) : 0
      const highlighted = selection?.id === id
      path.setStyle({
        fillColor: value ? scaleColors[Math.min(4, Math.floor(ratio * 5))] : noColor,
        color: highlighted ? '#081d13' : '#566f5c', weight: highlighted ? 2.1 : 0.65,
      })
      path.setTooltipContent(() => tooltip(path.feature.properties, value, i18n))
    }
  }, [boundaries, year, selection, i18n])

  useEffect(() => {
    const active = ref.current?.shapes.get(selection?.id)
    if (active) ref.current.map.fitBounds(active.getBounds(), { padding: [40, 40], maxZoom: 8,
      animate: !reduced, duration: 0.45 })
  }, [selection?.id, reduced])

  useEffect(() => {
    if (reset) ref.current?.map.fitBounds(ref.current.bounds, { padding: [12, 12], animate: !reduced, duration: 0.45 })
  }, [reset, reduced])

  return <div className="district-map" ref={element} role="region" aria-label={i18n.t('mapLabel')} />
}
