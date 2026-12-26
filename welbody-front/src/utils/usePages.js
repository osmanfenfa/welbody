import { useEffect, useRef, useState } from 'react'
import { errorMessage } from './files'

const AHEAD = 100

// A long list kept on the server, shown `size` rows at a time ("See more" shows the next ones).
// Rows are fetched 100 at a time, so most presses need no network.
//   fetchPage({ skip, limit }) must resolve to { rows, total, ...anything else the page needs }
// `key` names the list (view, filters, search): changing it starts again from the top.
// reload() fetches again and keeps the rows on screen meanwhile. `max` is the server's page limit.
export function usePages(fetchPage, key = '', { size = 20, max = 500 } = {}) {
  const [version, setVersion] = useState(0)
  const [shown, setShown] = useState({ key, n: size })
  const [state, setState] = useState({ key: null, want: null, rows: [], total: 0, data: null, error: '' })
  const n = shown.key === key ? shown.n : size
  const count = Math.ceil(n / AHEAD) * AHEAD
  const want = `${key}|${count}|${version}`
  const latest = useRef(fetchPage)
  useEffect(() => { latest.current = fetchPage })

  useEffect(() => {
    let live = true
    const run = async () => {
      let rows = []
      let first = null
      let total = 0
      do {
        const page = await latest.current({ skip: rows.length, limit: Math.min(max, count - rows.length) })
        if (!live) return
        first = first || page
        total = page.total
        rows = rows.concat(page.rows)
        if (!page.rows.length) break
      } while (rows.length < Math.min(count, total))
      setState({ key, want, rows, total, data: first, error: '' })
    }
    run().catch(e => {
      if (!live) return
      const error = errorMessage(e, 'Could not load. Check the connection and try again.')
      setState(s => (s.key === key ? { ...s, want, error } : { key, want, rows: [], total: 0, data: null, error }))
    })
    return () => { live = false }
  }, [key, count, want, max])

  const loading = state.key !== key
  const rows = loading ? [] : state.rows.slice(0, n)
  return {
    rows,
    total: loading ? 0 : state.total,
    data: loading ? null : state.data,
    error: loading ? '' : state.error,
    loading,
    reload: () => setVersion(v => v + 1),
    // Everything <SeeMore> needs.
    more: {
      left: loading ? 0 : Math.max(0, state.total - rows.length),
      busy: !loading && state.want !== want && n > state.rows.length,
      onMore: () => setShown({ key, n: rows.length + size }),
      onLess: rows.length > size ? () => setShown({ key, n: size }) : null,
    },
  }
}
