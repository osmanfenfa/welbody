import { useState, useEffect, useCallback } from 'react'
import { getPending, getInProgress, getCompleted, startRequest, submitResult } from '../../api/laboratory'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { Play, CheckCircle, FlaskConical } from 'lucide-react'

const TABS = [
  { key: 'pending',     label: 'Pending',     color: 'text-yellow-600' },
  { key: 'in_progress', label: 'In Progress', color: 'text-blue-600'   },
  { key: 'completed',   label: 'Completed',   color: 'text-green-600'  },
]

function ResultForm({ request, onSave, onCancel, saving }) {
  const [f, setF] = useState({ result_data: '', result_numeric: '', result_unit: '', reference_range: '', interpretation: '', abnormal_flag: 'Normal', technician_name: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave({ ...f, request_id: request.request_id, patient_id: request.patient_id, test_type: request.test_type }) }} className="space-y-4">
      <div className="p-3 bg-slate-50 rounded-lg mb-2">
        <p className="text-sm font-medium">{request.test_type}</p>
        <p className="text-xs text-slate-500">Patient: {request.patient_id} · Priority: {request.priority}</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="md:col-span-2"><label className="label">Result Data *</label><textarea className="input" rows={3} value={f.result_data} onChange={set('result_data')} required placeholder="Detailed test results…" /></div>
        <div><label className="label">Numeric Result</label><input className="input" type="number" step="any" value={f.result_numeric} onChange={set('result_numeric')} /></div>
        <div><label className="label">Unit</label><input className="input" value={f.result_unit} onChange={set('result_unit')} placeholder="e.g. mg/dL" /></div>
        <div><label className="label">Reference Range</label><input className="input" value={f.reference_range} onChange={set('reference_range')} placeholder="e.g. 70-110 mg/dL" /></div>
        <div><label className="label">Abnormal Flag</label>
          <select className="input" value={f.abnormal_flag} onChange={set('abnormal_flag')}>
            <option value="Normal">Normal</option><option value="Abnormal">Abnormal</option><option value="Critical">Critical</option>
          </select>
        </div>
        <div className="md:col-span-2"><label className="label">Interpretation</label><textarea className="input" rows={2} value={f.interpretation} onChange={set('interpretation')} /></div>
        <div><label className="label">Technician Name</label><input className="input" value={f.technician_name} onChange={set('technician_name')} /></div>
      </div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Submitting…':'Submit Result'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

export default function LabQueue() {
  const [tab, setTab] = useState('pending')
  const [data, setData] = useState({})
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(null)
  const [saving, setSaving] = useState(false)
  const [acting, setActing] = useState(null)

  const load = useCallback(async (t = tab) => {
    setLoading(true)
    try {
      let res
      if (t === 'pending')     res = await getPending()
      else if (t === 'in_progress') res = await getInProgress()
      else                     res = await getCompleted()
      setData(d => ({ ...d, [t]: res.data?.requests || res.data?.completed || res.data || [] }))
    } finally { setLoading(false) }
  }, [tab])

  useEffect(() => { load(tab) }, [tab])

  const handleStart = async (requestId) => {
    setActing(requestId)
    try { await startRequest(requestId); load(tab) } finally { setActing(null) }
  }

  const handleSubmitResult = async (formData) => {
    setSaving(true)
    try { await submitResult(formData); setModal(null); load(tab) } finally { setSaving(false) }
  }

  const items = data[tab] || []

  return (
    <div>
      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {TABS.map(t => (
          <button key={t.key} onClick={() => setTab(t.key)}
            className={`px-5 py-2.5 text-sm font-medium border-b-2 transition-colors ${tab === t.key ? `border-primary-600 ${t.color}` : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
            {t.label} {data[t.key] !== undefined && <span className="ml-1 text-xs bg-slate-100 px-1.5 py-0.5 rounded-full">{data[t.key]?.length || 0}</span>}
          </button>
        ))}
      </div>

      {loading ? <PageLoader /> : items.length === 0 ? (
        <div className="card"><EmptyState title={`No ${tab.replace('_',' ')} tests`} /></div>
      ) : (
        <div className="card overflow-hidden divide-y divide-slate-100">
          {items.map(r => (
            <div key={r.request_id} className="px-5 py-4 flex items-center justify-between gap-4">
              <div className="flex items-center gap-3 min-w-0">
                <div className="p-2 bg-blue-50 rounded-lg shrink-0">
                  <FlaskConical className="h-4 w-4 text-blue-600" />
                </div>
                <div className="min-w-0">
                  <p className="font-medium text-slate-900 text-sm">{r.test_type}</p>
                  <p className="text-xs text-slate-500">Patient: {r.patient_id} · Dr. {r.doctor_name}</p>
                  {r.clinical_indication && <p className="text-xs text-slate-400 truncate">{r.clinical_indication}</p>}
                  <p className="text-xs text-slate-400">{new Date(r.created_at).toLocaleString()}</p>
                </div>
              </div>
              <div className="flex flex-col sm:flex-row items-end sm:items-center gap-2 shrink-0">
                <Badge status={r.priority} />
                {tab === 'pending' && (
                  <button onClick={() => handleStart(r.request_id)} disabled={acting === r.request_id} className="btn-secondary text-xs py-1.5">
                    <Play className="h-3 w-3" /> Start
                  </button>
                )}
                {tab === 'in_progress' && (
                  <button onClick={() => setModal(r)} className="btn-primary text-xs py-1.5">
                    <CheckCircle className="h-3 w-3" /> Submit Result
                  </button>
                )}
                {tab === 'completed' && r.result && (
                  <Badge label={r.result.abnormal_flag || 'Done'} color={r.result.abnormal_flag === 'Normal' ? 'green' : 'red'} />
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title="Submit Lab Result" size="lg">
        {modal && <ResultForm request={modal} onSave={handleSubmitResult} onCancel={() => setModal(null)} saving={saving} />}
      </Modal>
    </div>
  )
}
