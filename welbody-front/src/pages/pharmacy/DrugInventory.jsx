import { useState, useEffect, useCallback } from 'react'
import { Plus, Search, Package, Upload } from 'lucide-react'
import { listDrugs, createDrug, updateDrugStock } from '../../api/pharmacy'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import DrugBulkUpload from '../../components/DrugBulkUpload'

function DrugForm({ onSave, onCancel, saving }) {
  const [f, setF] = useState({ name:'', generic_name:'', strength:'', formulation:'tablet', unit:'tablet', quantity_in_stock:0, reorder_level:10, supplier:'' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div><label className="label">Brand Name *</label><input className="input" value={f.name} onChange={set('name')} required /></div>
        <div><label className="label">Generic Name</label><input className="input" value={f.generic_name} onChange={set('generic_name')} /></div>
        <div><label className="label">Strength</label><input className="input" value={f.strength} onChange={set('strength')} placeholder="e.g. 500mg" /></div>
        <div><label className="label">Formulation</label>
          <select className="input" value={f.formulation} onChange={set('formulation')}>
            {['tablet','capsule','syrup','injection','cream','inhaler','drops','suppository'].map(v=><option key={v} value={v}>{v}</option>)}
          </select>
        </div>
        <div><label className="label">Stock Qty</label><input className="input" type="number" value={f.quantity_in_stock} onChange={set('quantity_in_stock')} /></div>
        <div><label className="label">Reorder Level</label><input className="input" type="number" value={f.reorder_level} onChange={set('reorder_level')} /></div>
        <div><label className="label">Supplier</label><input className="input" value={f.supplier} onChange={set('supplier')} /></div>
      </div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Add Drug'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

export default function DrugInventory() {
  const [drugs, setDrugs] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(false)
  const [saving, setSaving] = useState(false)
  const [bulkOpen, setBulkOpen] = useState(false)
  const [stockModal, setStockModal] = useState(null)
  const [stockDelta, setStockDelta] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    listDrugs({ limit: 500 }).then(r => setDrugs(r.data.drugs || r.data || [])).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const filtered = drugs.filter(d =>
    d.name.toLowerCase().includes(search.toLowerCase()) ||
    (d.generic_name || '').toLowerCase().includes(search.toLowerCase())
  )

  const handleCreate = async (data) => {
    setSaving(true)
    try { await createDrug(data); setModal(false); load() } finally { setSaving(false) }
  }

  const handleUpdateStock = async () => {
    if (!stockDelta) return
    await updateDrugStock(stockModal.drug_id, { operation: 'increment', quantity: parseInt(stockDelta) })
    setStockModal(null); setStockDelta(''); load()
  }

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search drugs…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <button onClick={() => setBulkOpen(true)} className="btn-secondary shrink-0"><Upload className="h-4 w-4" /> Bulk upload</button>
        <button onClick={() => setModal(true)} className="btn-primary shrink-0"><Plus className="h-4 w-4" /> Add Drug</button>
      </div>

      {loading ? <PageLoader /> : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.length === 0 && <EmptyState title="No drugs found" />}
          {filtered.map(d => {
            const low = d.quantity_in_stock <= d.reorder_level
            return (
              <div key={d.drug_id} className="card p-5">
                <div className="flex items-start justify-between mb-3">
                  <div className="p-2.5 bg-primary-50 rounded-xl"><Package className="h-5 w-5 text-primary-600" /></div>
                  <Badge label={low ? 'Low Stock' : 'In Stock'} color={low ? 'red' : 'green'} />
                </div>
                <h3 className="font-semibold text-slate-900">{d.name}</h3>
                {d.generic_name && <p className="text-xs text-slate-500">{d.generic_name}</p>}
                <p className="text-xs text-slate-400 mt-0.5">{d.strength} · {d.formulation}</p>
                <div className="mt-3 flex items-center justify-between">
                  <div>
                    <p className="text-lg font-bold text-slate-900">{d.quantity_in_stock}</p>
                    <p className="text-xs text-slate-400">Reorder at {d.reorder_level}</p>
                  </div>
                  <button onClick={() => setStockModal(d)} className="btn-secondary text-xs py-1.5">Update Stock</button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      <Modal open={modal} onClose={() => setModal(false)} title="Add Drug" size="lg">
        <DrugForm onSave={handleCreate} onCancel={() => setModal(false)} saving={saving} />
      </Modal>

      <Modal open={bulkOpen} onClose={() => setBulkOpen(false)} title="Bulk upload medicines" size="lg">
        {bulkOpen && <DrugBulkUpload onDone={load} onClose={() => setBulkOpen(false)} />}
      </Modal>

      <Modal open={!!stockModal} onClose={() => setStockModal(null)} title={`Update Stock — ${stockModal?.name}`} size="sm">
        <div className="space-y-4">
          <p className="text-sm text-slate-500">Current stock: <span className="font-bold text-slate-800">{stockModal?.quantity_in_stock}</span></p>
          <div>
            <label className="label">Add Quantity</label>
            <input className="input" type="number" value={stockDelta} onChange={e => setStockDelta(e.target.value)} placeholder="e.g. 50" />
          </div>
          <div className="flex gap-3">
            <button onClick={handleUpdateStock} className="btn-primary">Update</button>
            <button onClick={() => { setStockModal(null); setStockDelta('') }} className="btn-secondary">Cancel</button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
