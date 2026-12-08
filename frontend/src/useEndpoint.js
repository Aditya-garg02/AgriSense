import { useEffect, useState } from 'react'
import { request } from './api'

export function useEndpoint(path, body, delay = 0) {
  const payload = body === undefined ? '' : JSON.stringify(body)
  const key = path ? `${path}\n${payload}` : ''
  const [snapshot, setSnapshot] = useState({ key: '', data: null, error: null })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      request(path, { body: payload ? JSON.parse(payload) : undefined, signal: controller.signal })
        .then((data) => { if (!controller.signal.aborted) setSnapshot({ key, data, error: null }) })
        .catch((error) => { if (!controller.signal.aborted) setSnapshot({ key, data: null, error }) })
    }, delay)
    return () => { clearTimeout(timer); controller.abort() }
  }, [key, path, payload, delay])
  const current = snapshot.key === key
  return { data: current ? snapshot.data : null, loading: Boolean(path) && !current,
    previous: snapshot.data, error: current ? snapshot.error : null }
}
