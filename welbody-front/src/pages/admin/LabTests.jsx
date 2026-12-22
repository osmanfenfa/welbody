import { useCallback, useEffect, useMemo, useState } from 'react'
import { Plus, Search } from 'lucide-react'
import { addLabTest, listLabTests, updateLabTest } from '../../api/labCatalog'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import { errorMessage } from '../../utils/files'

const EMPTY = { code: '', name: '', category: '', specimen: '', unit: '', reference_range: '', turnaround_hours: '' }

export default function LabTests() {
  const [catalog, setCatalog] = useState({ tests: [], categories: [] })
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [modal, setModal] = useState(false)
  const [f, setF] = useState(EMPTY)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const load = useCallback(() => {
    listLabTests({ include_inactive: true }).then(r => setCatalog(r.data)).finally(() => setLoading(false))
  }, [])
  useEffect(() => { load() }, [load])

  const shown = useMemo(() => catalog.tests.filter(t => (!category || t.category === category) &&
    `${t.name} ${t.code}`.toLowerCase().includes(search.toLowerCase())), [catalog, search, category])

  const save = async (e) => {
    e.preventDefault()
    setSaving(true); setError('')
    const body = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ''))
    if (body.turnaround_hours) body.turnaround_hours = Number(body.turnaround_hours)
    try { await addLabTest(body); setModal(false); setF(EMPTY); load() }
    catch (err) { setError(errorMessage(err, 'Could not add the test')) } finally { setSaving(false) }
  }

  const toggle = async (t) => {
    try { await updateLabTest(t.id, { is_active: !t.is_active }); load() } catch (e) { alert(errorMessage(e, 'Update failed')) }
  }

  if (loading) return <PageLoader />

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder={`Search ${catalog.tests.length} tests…`} value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <select className="input w-auto" value={category} onChange={e => setCategory(e.target.value)}>
          <option value="">All categories</option>{catalog.categories.map(c => <option key={c}>{c}</option>)}
        </select>
        <button onClick={() => { setError(''); setModal(true) }} className="btn-primary"><Plus className="h-4 w-4" /> Add test</button>
      </div>
      <p className="text-xs text-slate-500 mb-3">The shared catalog of common tests is the same for every hospital. Tests you add are visible only to your hospital, and you can switch them off.</p>

      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead className="bg-slate-50 border-b border-slate-100"><tr>
            {['Code', 'Test', 'Category', 'Specimen', 'Reference range', 'Turnaround', ''].map(h => <th key={h} className="table-th">{h}</th>)}
          </tr></thead>
          <tbody className="divide-y divide-slate-100">
            {shown.map(t => (
              <tr key={t.id} className={t.is_active ? '' : 'opacity-50'}>
                <td className="table-td font-mono text-xs">{t.code}</td>
                <td className="table-td font-medium">{t.name} {t.is_custom && <Badge label="your hospital" color="purple" className="ml-1" />}</td>
                <td className="table-td text-xs">{t.category}</td>
                <td className="table-td text-xs">{t.specimen || '—'}</td>
                <td className="table-td text-xs">{t.reference_range ? `${t.reference_range}${t.unit ? ` ${t.unit}` : ''}` : '—'}</td>
                <td className="table-td text-xs">{t.turnaround_hours != null ? `${t.turnaround_hours} h` : '—'}</td>
                <td className="table-td text-right">{t.is_custom && <button onClick={() => toggle(t)} className="text-xs text-primary-600 hover:underline">{t.is_active ? 'Switch off' : 'Switch on'}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal open={modal} onClose={() => setModal(false)} title="Add a lab test" size="lg">
        <form onSubmit={save} className="space-y-4">
          {error && <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div><label className="label">Code *</label><input className="input" required maxLength={30} value={f.code} onChange={e => setF(p => ({ ...p, code: e.target.value }))} /></div>
            <div className="md:col-span-2"><label className="label">Name *</label><input className="input" required minLength={2} value={f.name} onChange={e => setF(p => ({ ...p, name: e.target.value }))} /></div>
            <div><label className="label">Category *</label><input className="input" required list="lab-categories" value={f.category} onChange={e => setF(p => ({ ...p, category: e.target.value }))} />
              <datalist id="lab-categories">{catalog.categories.map(c => <option key={c} value={c} />)}</datalist></div>
            <div><label className="label">Specimen</label><input className="input" value={f.specimen} onChange={e => setF(p => ({ ...p, specimen: e.target.value }))} /></div>
            <div><label className="label">Turnaround (hours)</label><input className="input" type="number" min="0" value={f.turnaround_hours} onChange={e => setF(p => ({ ...p, turnaround_hours: e.target.value }))} /></div>
            <div><label className="label">Unit</label><input className="input" value={f.unit} onChange={e => setF(p => ({ ...p, unit: e.target.value }))} /></div>
            <div className="md:col-span-2"><label className="label">Reference range</label><input className="input" value={f.reference_range} onChange={e => setF(p => ({ ...p, reference_range: e.target.value }))} /></div>
          </div>
          <div className="flex gap-3"><button type="submit" disabled={saving} className="btn-primary">{saving ? 'Saving…' : 'Add test'}</button><button type="button" onClick={() => setModal(false)} className="btn-secondary">Cancel</button></div>
        </form>
      </Modal>
    </div>
  )
}
