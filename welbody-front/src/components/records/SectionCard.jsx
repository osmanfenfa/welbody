import { useState } from 'react'
import { CheckCircle2, ChevronDown, Circle, Pencil, Plus, Trash2 } from 'lucide-react'
import Modal from '../Modal'
import { SectionForm, SectionView } from './fields'
import { formatValue } from './logic'
import { fmtDateTime } from '../../utils/dates'
import { Paged } from '../ui'

// Coloured text, no background. Shades are dark enough to read on white (yellow uses a
// darker gold so it stays legible).
const COLOURS = {
  Red: 'text-red-600', Orange: 'text-orange-600',
  Yellow: 'text-yellow-700', Green: 'text-green-700',
}

// Triage colour as a label (never colour alone: the category is written out).
export function TriageChip({ category, colour, size = 'sm' }) {
  if (!category) return null
  const text = size === 'lg' ? 'text-base' : 'text-xs'
  return (
    <span className={`inline-flex items-center gap-1 font-bold ${text} ${COLOURS[colour] || 'text-slate-700'}`}>
      {colour ? `${colour} · ` : ''}{category}
    </span>
  )
}

function ItemSummary({ section, item }) {
  const title = item[section.item_label] === 'Other' && item.other_symptom ? item.other_symptom
    : item[section.item_label] === 'Other' && item.other_test ? item.other_test : item[section.item_label]
  const details = section.fields
    .filter(f => f.key !== section.item_label && !['notes', 'description'].includes(f.key))
    .map(f => [f.label, formatValue(f, item[f.key])])
    .filter(([, v]) => v)
    .slice(0, 6)
  return (
    <div className="min-w-0">
      <p className="text-sm font-medium text-slate-900">{title}</p>
      {details.length > 0 && <p className="text-xs text-slate-500">{details.map(([l, v]) => `${l}: ${v}`).join(' · ')}</p>}
      {(item.notes || item.description) && <p className="mt-0.5 whitespace-pre-wrap text-xs text-slate-600">{item.notes || item.description}</p>}
      <p className="mt-0.5 text-[11px] text-slate-400">{item.recorded_by}{item.recorded_at ? ` · ${fmtDateTime(item.recorded_at)}` : ''}{item.edited_by ? ` · edited by ${item.edited_by}` : ''}</p>
    </div>
  )
}

/** One record section: what is recorded, who recorded it, and editing for those allowed. */
export default function SectionCard({ section, payload, canEdit, onSave, onAdd, onUpdate, onDelete, defaultOpen }) {
  const [open, setOpen] = useState(!!defaultOpen)
  const [editing, setEditing] = useState(false)
  const [itemModal, setItemModal] = useState(null) // { item } or { item: null } for a new one
  const data = payload?.data
  const isList = section.kind === 'list'
  const done = isList ? Array.isArray(data) && data.length > 0 : data && Object.keys(data).length > 0
  const headingId = `section-${section.key}`

  return (
    <section className="card" aria-labelledby={headingId}>
      <div className="flex items-center gap-3 px-4 py-3">
        <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
          className="flex min-w-0 flex-1 items-center gap-2 text-left">
          {done
            ? <CheckCircle2 className="h-4 w-4 shrink-0 text-green-600" aria-label="Recorded" />
            : <Circle className="h-4 w-4 shrink-0 text-slate-300" aria-label="Not recorded yet" />}
          <h3 id={headingId} className="truncate text-sm font-semibold text-slate-900">{section.title}</h3>
          {isList && done && <span className="rounded-full bg-slate-100 px-1.5 text-xs text-slate-600">{data.length}</span>}
          <ChevronDown className={`ml-auto h-4 w-4 shrink-0 text-slate-400 transition ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
        </button>
        {canEdit && !isList && (
          <button type="button" onClick={() => { setOpen(true); setEditing(true) }} className="btn-ghost px-2 py-1 text-xs">
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />{done ? 'Edit' : 'Record'}
          </button>
        )}
        {canEdit && isList && (
          <button type="button" onClick={() => { setOpen(true); setItemModal({ item: null }) }} className="btn-ghost px-2 py-1 text-xs">
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />Add
          </button>
        )}
      </div>

      {open && (
        <div className="border-t border-slate-100 px-4 py-4">
          {editing ? (
            <SectionForm section={section} initial={data}
              onCancel={() => setEditing(false)}
              onSave={async (answers) => { await onSave(answers); setEditing(false) }} />
          ) : isList ? (
            done ? (
              <Paged as="ul" className="divide-y divide-slate-100">
                {data.map(item => (
                  <li key={item.id} className="flex items-start justify-between gap-3 py-2">
                    <ItemSummary section={section} item={item} />
                    {canEdit && (
                      <div className="flex shrink-0 gap-1">
                        <button type="button" onClick={() => setItemModal({ item })} className="btn-ghost p-1.5" aria-label={`Edit ${item[section.item_label]}`}>
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button type="button" className="btn-ghost p-1.5 text-red-600" aria-label={`Remove ${item[section.item_label]}`}
                          onClick={() => { if (confirm('Remove this entry? The change is recorded in the audit log.')) onDelete(item.id) }}>
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </Paged>
            ) : <p className="text-sm text-slate-400">Nothing recorded yet.</p>
          ) : (
            <SectionView section={section} data={data} />
          )}
          {payload?.updated_by && !editing && (
            <p className="mt-3 text-[11px] text-slate-400">Last updated by {payload.updated_by} · {fmtDateTime(payload.updated_at)}</p>
          )}
        </div>
      )}

      <Modal open={!!itemModal} onClose={() => setItemModal(null)} size="lg"
        title={itemModal?.item ? `Edit: ${section.title.toLowerCase()}` : `Add to ${section.title.toLowerCase()}`}>
        {itemModal && (
          <SectionForm section={section} initial={itemModal.item} saveLabel={itemModal.item ? 'Save' : 'Add'}
            onCancel={() => setItemModal(null)}
            onSave={async (answers) => {
              if (itemModal.item) await onUpdate(itemModal.item.id, answers)
              else await onAdd(answers)
              setItemModal(null)
            }} />
        )}
      </Modal>
    </section>
  )
}
