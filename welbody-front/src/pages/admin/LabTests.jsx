import { useCallback, useEffect, useMemo, useState } from 'react'
import { Plus, Search } from 'lucide-react'
import { addLabTest, listLabTests, updateLabTest } from '../../api/labCatalog'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import { errorMessage } from '../../utils/files'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { Paged } from '../../components/ui'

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

  const setField = k => e => setF(p => ({ ...p, [k]: e.target.value }))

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

      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead className="bg-slate-50 border-b border-slate-100"><tr>
            {['Code', 'Test', 'Category', 'Specimen', 'Reference range', 'Turnaround', ''].map(h => <th key={h} className="table-th">{h}</th>)}
          </tr></thead>
          <Paged as="tbody" step={20} cols={7} key={`${category}|${search}`} className="divide-y divide-slate-100">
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
          </Paged>
        </table>
      </div>

      <Modal open={modal} onClose={() => setModal(false)} title="Add lab test" size="lg">
        <form onSubmit={save} className="space-y-4">
          <FormError error={error} />
          <FormGrid cols={3}>
            <Field label="Code" required><input className="input" required maxLength={30} value={f.code} onChange={setField('code')} autoFocus /></Field>
            <Field label="Name" required span={2}><input className="input" required minLength={2} value={f.name} onChange={setField('name')} /></Field>
            <Field label="Category" required>
              <input className="input" required list="lab-categories" value={f.category} onChange={setField('category')} />
              <datalist id="lab-categories">{catalog.categories.map(c => <option key={c} value={c} />)}</datalist>
            </Field>
            <Field label="Specimen"><input className="input" value={f.specimen} onChange={setField('specimen')} /></Field>
            <Field label="Turnaround (h)"><input className="input" type="number" inputMode="numeric" min="0" value={f.turnaround_hours} onChange={setField('turnaround_hours')} /></Field>
            <Field label="Unit"><input className="input" value={f.unit} onChange={setField('unit')} /></Field>
            <Field label="Reference range" span={2}><input className="input" value={f.reference_range} onChange={setField('reference_range')} /></Field>
          </FormGrid>
          <FormActions saving={saving} onCancel={() => setModal(false)} label="Add test" />
        </form>
      </Modal>
    </div>
  )
}
