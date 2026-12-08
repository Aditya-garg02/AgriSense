import { useEffect, useRef, useState } from 'react'
import { animate, motion, useReducedMotion } from 'framer-motion'

const growthPaths = [
  'M12 48H50 M27 46Q31 39 35 46',
  'M31 46V20 M31 32C23 20 16 22 14 15C25 13 31 18 31 25',
  'M31 28C44 25 43 13 50 10C38 8 32 13 31 21',
]

export function Count({ value, format }) {
  const reduced = useReducedMotion()
  const current = useRef(0)
  const [shown, setShown] = useState(reduced || value == null ? value : 0)
  useEffect(() => {
    if (reduced || value == null) {
      current.current = value ?? 0
      setShown(value)
      return
    }
    const controls = animate(current.current, value, {
      duration: 0.43, ease: [0.22, 0.61, 0.36, 1],
      onUpdate: (number) => { current.current = number; setShown(number) },
    })
    return () => controls.stop()
  }, [value, reduced])
  return <><span aria-hidden="true">{shown == null ? '—' : format(shown)}</span>
    <span className="sr-only">{value == null ? '—' : format(value)}</span></>
}

export function Reveal({ className, children, order = 0, id }) {
  const reduced = useReducedMotion()
  return <motion.section className={className} id={id} data-pdf-break data-reveal
    initial={reduced ? false : { opacity: 0, y: 6 }} whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, amount: 0.07 }}
    transition={{ duration: reduced ? 0 : 0.34, delay: reduced ? 0 : (order % 3) * 0.05 }}>
    {children}
  </motion.section>
}

export function CropPlant({ stages, i18n }) {
  const reduced = useReducedMotion()
  const names = (stages ?? []).map(({ stage }) => i18n.t(stage === 'sowing' ? 'stage_sowing' : stage))
  return <div className="crop-loading-mark">
    <svg viewBox="0 0 62 54" aria-hidden="true">
      {growthPaths.map((path, index) => <motion.path key={path} d={path}
        fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"
        initial={reduced ? false : { pathLength: 0 }} animate={{ pathLength: 1 }}
        transition={{ duration: reduced ? 0 : 0.26, delay: reduced ? 0 : index * 0.12 }} />)}
    </svg>
    {names.length > 0 && <span>{names.join(' · ')}</span>}
  </div>
}

export function ClimateSky({ conditions }) {
  const [hour] = useState(() => Number(new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata', hour: '2-digit', hourCycle: 'h23',
  }).format(new Date())))
  if (!conditions) return null
  const rain = conditions.rainfall?.value
  const humidity = conditions.humidity?.value
  const temperature = conditions.temperature?.value
  const sky = hour >= 19 || hour < 6 ? 'night' : rain != null && rain >= 480 ? 'rain'
    : humidity != null && humidity >= 74 ? 'mist'
      : rain != null && temperature != null && temperature >= 28 && rain < 250 ? 'sun' : null
  return sky && <div key={sky} className={`climate-sky sky-${sky}`} aria-hidden="true" />
}
