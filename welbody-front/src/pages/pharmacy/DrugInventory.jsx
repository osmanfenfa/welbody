import { useState, useEffect, useCallback, useMemo } from 'react'
import { Plus, Search, Upload, PackagePlus } from 'lucide-react'
import { listDrugs, createDrug, updateDrugStock } from '../../api/pharmacy'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import DrugBulkUpload from '../../components/DrugBulkUpload'
import { Field, FormActions, FormError, FormGrid, Segmented } from '../../components/form'
import { errorMessage } from '../../utils/files'

const FORMS = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'inhaler', 'drops', 'suppository', 'sachet']
const PAGE = 100

function DrugForm({ onSave, onCancel, saving, error }) {
  const [f, setF] = useState({ name: '', generic_name: '', strength: '', formulation: 'tablet', unit: '', quantity_in_stock: '', reorder_level: '', expiration_date: '', supplier: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  const submit = (e) => {
    e.preventDefault()
    const body = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ''))
    body.quantity_in_stock = Number(f.quantity_in_stock || 0)
    body.reorder_level = Number(f.reorder_level || 0)
    onSave(body)
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <FormGrid>
        <Field label="Name" required><input className="input" value={f.name} onChange={set('name')} required autoFocus /></Field>
        <Field label="Generic name"><input className="input" value={f.generic_name} onChange={set('generic_name')} /></Field>
        <Field label="Strength"><input className="input" value={f.strength} onChange={set('strength')} placeholder="500mg" /></Field>
        <Field label="Form">
          <select className="input capitalize" value={f.formulation} onChange={set('formulation')}>{FORMS.map(v => <option key={v} value={v}>{v}</option>)}</select>
        </Field>
        <Field label="Quantity"><input className="input" type="number" min="0" value={f.quantity_in_stock} onChange={set('quantity_in_stock')} placeholder="0" /></Field>
        <Field label="Reorder at"><input className="input" type="number" min="0" value={f.reorder_level} onChange={set('reorder_level')} placeholder="0" /></Field>
        <Field label="Expiry"><input className="input" type="date" value={f.expiration_date} onChange={set('expiration_date')} /></Field>
        <Field label="Supplier"><input className="input" value={f.supplier} onChange={set('supplier')} /></Field>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} label="Add medicine" />
    </form>
  )
}

function StockForm({ drug, onSave, onCancel, saving, error }) {
  const [operation, setOperation] = useState('increment')
  const [quantity, setQuantity] = useState('')
  const n = Number(quantity || 0)
  const after = operation === 'increment' ? drug.quantity_in_stock + n : operation === 'decrement' ? drug.quantity_in_stock - n : n
  return (
    <form onSubmit={e => { e.preventDefault(); onSave({ operation, quantity: n }) }} className="space-y-4">
      <FormError error={error} />
      <Segmented size="sm" value={operation} onChange={setOperation}
        options={[{ value: 'increment', label: 'Receive' }, { value: 'decrement', label: 'Remove' }, { value: 'set', label: 'Set to' }]} />
      <FormGrid>
        <Field label="Quantity" required><input className="input" type="number" inputMode="numeric" min="0" value={quantity} onChange={e => setQuantity(e.target.value)} required autoFocus /></Field>
        <Field label="Stock after">
          <div className={`input flex items-center font-semibold ${after < 0 ? 'text-red-600' : 'text-slate-800'}`}>{drug.quantity_in_stock} → {after}</div>
        </Field>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} label="Update stock" disabled={!quantity || after < 0} />
    </form>
  )
}

export default function DrugInventory() {
  const [drugs, setDrugs] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [lowOnly, setLowOnly] = useState(false)
  const [shown, setShown] = useState(PAGE)
  const [modal, setModal] = useState(null) // 'add' | 'bulk' | { stock: drug }
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    // The API returns up to 500 per page; read every page so large inventories are complete.
    const all = []
    for (let skip = 0; ; skip += 500) {
      const { data } = await listDrugs({ skip, limit: 500 })
      const page = data.drugs || data || []
      all.push(...page)
      if (page.length < 500) break
    }
    setDrugs(all)
    setLoading(false)
  }, [])

  useEffect(() => { load().catch(() => setLoading(false)) }, [load])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return drugs.filter(d => (!lowOnly || d.quantity_in_stock <= d.reorder_level) &&
      (!q || `${d.name} ${d.generic_name || ''} ${d.strength || ''}`.toLowerCase().includes(q)))
  }, [drugs, search, lowOnly])
  const lowCount = useMemo(() => drugs.filter(d => d.quantity_in_stock <= d.reorder_level).length, [drugs])

  const open = (m) => { setError(''); setModal(m) }
  const save = async (fn) => {
    setSaving(true); setError('')
    try { await fn(); setModal(null); load() } catch (e) { setError(errorMessage(e, 'Could not save')) } finally { setSaving(false) }
  }

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search medicines" value={search} onChange={e => { setSearch(e.target.value); setShown(PAGE) }} />
        </div>
        <button onClick={() => { setLowOnly(v => !v); setShown(PAGE) }} className={lowOnly ? 'btn-primary shrink-0' : 'btn-secondary shrink-0'}>
          Low stock <span className={`rounded-full px-1.5 text-xs ${lowOnly ? 'bg-white/20' : 'bg-red-50 text-red-600'}`}>{lowCount}</span>
        </button>
        <button onClick={() => open('bulk')} className="btn-secondary shrink-0"><Upload className="h-4 w-4" /> Bulk upload</button>
        <button onClick={() => open('add')} className="btn-primary shrink-0"><Plus className="h-4 w-4" /> Add</button>
      </div>

      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-xs text-slate-500">{filtered.length} of {drugs.length} medicines</div>
          {filtered.length === 0 ? <EmptyState title="No medicines found" /> : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-slate-50 border-b border-slate-100">
                  <tr>
                    <th className="table-th">Medicine</th>
                    <th className="table-th">Form</th>
                    <th className="table-th text-right">Stock</th>
                    <th className="table-th">Expiry</th>
                    <th className="table-th w-28"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.slice(0, shown).map(d => {
                    const low = d.quantity_in_stock <= d.reorder_level
                    return (
                      <tr key={d.drug_id} className="hover:bg-slate-50">
                        <td className="table-td">
                          <p className="font-medium text-slate-900">{d.name} <span className="font-normal text-slate-500">{d.strength}</span></p>
                          {d.generic_name && d.generic_name !== d.name && <p className="text-xs text-slate-400">{d.generic_name}</p>}
                        </td>
                        <td className="table-td capitalize text-slate-500">{d.formulation || '—'}</td>
                        <td className="table-td text-right">
                          <span className="font-semibold text-slate-900">{d.quantity_in_stock}</span>
                          {low && <Badge label="Low" color="red" className="ml-2" />}
                        </td>
                        <td className="table-td text-slate-500">{d.expiration_date || '—'}</td>
                        <td className="table-td text-right">
                          <button onClick={() => open({ stock: d })} className="btn-ghost text-xs py-1 px-2"><PackagePlus className="h-3.5 w-3.5" />Stock</button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {filtered.length > shown && (
                <div className="border-t border-slate-100 p-3 text-center">
                  <button onClick={() => setShown(s => s + PAGE)} className="btn-ghost text-sm">Show more ({filtered.length - shown} left)</button>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <Modal open={modal === 'add'} onClose={() => setModal(null)} title="Add medicine" size="lg">
        {modal === 'add' && <DrugForm onSave={(body) => save(() => createDrug(body))} onCancel={() => setModal(null)} saving={saving} error={error} />}
      </Modal>

      <Modal open={modal === 'bulk'} onClose={() => setModal(null)} title="Bulk upload" size="lg">
        {modal === 'bulk' && <DrugBulkUpload onDone={load} onClose={() => setModal(null)} />}
      </Modal>

      <Modal open={!!modal?.stock} onClose={() => setModal(null)} title={modal?.stock ? `${modal.stock.name} ${modal.stock.strength || ''}` : ''} size="sm">
        {modal?.stock && <StockForm drug={modal.stock} onSave={(body) => save(() => updateDrugStock(modal.stock.drug_id, body))} onCancel={() => setModal(null)} saving={saving} error={error} />}
      </Modal>
    </div>
  )
}
