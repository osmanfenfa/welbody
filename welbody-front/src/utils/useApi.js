import { useEffect, useState } from 'react'
import { errorMessage } from './files'

// Loads data for a page. `key` names what is loaded (change it to load something else);
// reload() fetches again and keeps showing the old data meanwhile (no flicker).
export function useApi(fetcher, key = '') {
  const [version, setVersion] = useState(0)
  const [state, setState] = useState({ key: null, data: null, error: '' })
  const want = `${key}:${version}`

  useEffect(() => {
    let live = true
    fetcher()
      .then(r => { if (live) setState({ key: want, data: r.data, error: '' }) })
      .catch(e => { if (live) setState(s => ({ key: want, data: s.data, error: errorMessage(e, 'Could not load. Check the connection and try again.') })) })
    return () => { live = false }
    // The fetcher is a new function every render; `want` says when to fetch again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [want])

  return {
    data: state.data,
    error: state.key === want ? state.error : '',
    loading: state.key !== want && state.data === null,
    refreshing: state.key !== want,
    reload: () => setVersion(v => v + 1),
  }
}

// Runs an action (save, approve...) and reports its error as text.
export async function attempt(fn, setError, fallback = 'That did not work. Try again.') {
  setError('')
  try {
    return await fn()
  } catch (e) {
    setError(errorMessage(e, fallback))
    return null
  }
}

export const todayISO = () => new Date().toLocaleDateString('en-CA')
export const addDaysISO = (iso, n) => {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + n)
  return d.toLocaleDateString('en-CA')
}
export const weekdayShort = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString([], { weekday: 'short' })
export const dayMonth = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString([], { day: 'numeric', month: 'short' })
