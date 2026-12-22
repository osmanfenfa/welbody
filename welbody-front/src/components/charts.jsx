import { useRef, useState } from 'react'

// Single-series charts for the admin analytics page. One series per chart, so no
// legend: each chart's title names what it plots. Colours come from CSS roles below.
const SERIES = '#257de0'      // categorical slot 1
const GRID = '#e2e8f0'
const TEXT_2 = '#64748b'

function niceMax(v) {
  if (v <= 4) return 4
  const pow = 10 ** Math.floor(Math.log10(v))
  const step = [1, 2, 2.5, 5, 10].map(s => s * pow).find(s => v / s <= 4) || pow * 10
  return Math.ceil(v / step) * step
}

const shortDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString([], { month: 'short', day: 'numeric' })

// Daily counts as a 2px line over a faint area, with a crosshair tooltip that snaps to the day.
export function DailyLineChart({ data, label }) {
  const ref = useRef(null)
  const [hover, setHover] = useState(null)
  const W = 560, H = 180, L = 32, R = 12, T = 12, B = 24
  const max = niceMax(Math.max(0, ...data.map(d => d.count)))
  const x = (i) => L + (data.length <= 1 ? 0 : (i / (data.length - 1)) * (W - L - R))
  const y = (v) => T + (1 - v / max) * (H - T - B)
  const line = data.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d.count).toFixed(1)}`).join(' ')
  const area = data.length ? `${line} L${x(data.length - 1)},${y(0)} L${x(0)},${y(0)} Z` : ''
  const ticks = [0, max / 2, max]
  const labelEvery = Math.max(1, Math.ceil(data.length / 6))

  const onMove = (e) => {
    const box = ref.current.getBoundingClientRect()
    const px = ((e.clientX - box.left) / box.width) * W
    const i = Math.round(((px - L) / (W - L - R)) * (data.length - 1))
    setHover(Math.min(data.length - 1, Math.max(0, i)))
  }
  const point = hover != null ? data[hover] : null

  return (
    <div className="relative">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label={label}
        onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
        {ticks.map(t => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth="1" />
            <text x={L - 6} y={y(t) + 3} textAnchor="end" fontSize="10" fill={TEXT_2}>{Number.isInteger(t) ? t : t.toFixed(1)}</text>
          </g>
        ))}
        {data.map((d, i) => (i % labelEvery === 0 || i === data.length - 1) && (
          <text key={d.date} x={x(i)} y={H - 6} textAnchor={i === 0 ? 'start' : i === data.length - 1 ? 'end' : 'middle'} fontSize="10" fill={TEXT_2}>{shortDate(d.date)}</text>
        ))}
        <path d={area} fill={SERIES} opacity="0.1" />
        <path d={line} fill="none" stroke={SERIES} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        {point && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={T} y2={y(0)} stroke={TEXT_2} strokeWidth="1" />
            <circle cx={x(hover)} cy={y(point.count)} r="4.5" fill={SERIES} stroke="#fff" strokeWidth="2" />
          </g>
        )}
        <rect x={L} y={T} width={W - L - R} height={H - T - B} fill="transparent" />
      </svg>
      {point && (
        <div className="pointer-events-none absolute top-1 bg-white border border-slate-200 shadow-sm rounded-lg px-2.5 py-1.5 text-xs"
          style={{ left: `${(x(hover) / W) * 100}%`, transform: `translateX(${hover > data.length / 2 ? '-105%' : '5%'})` }}>
          <p className="font-semibold text-slate-900">{point.count}</p>
          <p className="text-slate-500">{shortDate(point.date)}</p>
        </div>
      )}
    </div>
  )
}

// Ranked horizontal bars: one colour, value at the bar tip, hover shows the share.
export function BarList({ items, empty = 'No data in this period' }) {
  const [hover, setHover] = useState(null)
  if (!items?.length) return <p className="text-sm text-slate-400 py-6 text-center">{empty}</p>
  const max = Math.max(...items.map(i => i.count))
  const total = items.reduce((s, i) => s + i.count, 0)
  return (
    <ul className="space-y-2.5">
      {items.map((item, i) => (
        <li key={item.label} className="relative" onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}
          tabIndex={0} onFocus={() => setHover(i)} onBlur={() => setHover(null)}>
          <div className="flex items-baseline justify-between text-xs mb-1 gap-2">
            <span className="text-slate-700 truncate capitalize">{String(item.label).replace(/_/g, ' ')}</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex-1 h-3">
              <div className="h-3 rounded-r" style={{ width: `${Math.max(2, (item.count / max) * 100)}%`, background: SERIES, opacity: hover == null || hover === i ? 1 : 0.55 }} />
            </div>
            <span className="text-xs font-semibold text-slate-800 tabular-nums w-10 text-right">{item.count}</span>
          </div>
          {hover === i && (
            <div className="absolute right-12 -top-1 z-10 bg-white border border-slate-200 shadow-sm rounded-lg px-2.5 py-1.5 text-xs pointer-events-none">
              <span className="font-semibold text-slate-900">{Math.round((item.count / total) * 100)}%</span>
              <span className="text-slate-500"> of {total}</span>
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}

export function DataTable({ columns, rows }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr>{columns.map(c => <th key={c} className="table-th">{c}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className="table-td tabular-nums">{v}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  )
}
