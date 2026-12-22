const variants = {
  green:  'bg-green-100 text-green-700',
  red:    'bg-red-100 text-red-700',
  yellow: 'bg-yellow-100 text-yellow-700',
  blue:   'bg-blue-100 text-blue-700',
  purple: 'bg-purple-100 text-purple-700',
  gray:   'bg-slate-100 text-slate-600',
  teal:   'bg-teal-100 text-teal-700',
  orange: 'bg-orange-100 text-orange-700',
}

const statusMap = {
  // priorities
  emergency: 'red', urgent: 'orange', routine: 'blue',
  // appointment
  scheduled: 'blue', confirmed: 'teal', in_progress: 'purple',
  completed: 'green', cancelled: 'red', no_show: 'gray',
  // lab
  requested: 'yellow', pending: 'yellow',
  // prescriptions
  issued: 'blue', dispensed: 'green', draft: 'gray',
  // assignment
  active: 'green',
  // feedback
  open: 'yellow', in_review: 'blue', resolved: 'green', dismissed: 'gray',
  // roles
  ADMIN: 'purple', DOCTOR: 'blue', NURSE: 'teal', SURGEON: 'orange',
  TRIAGE: 'yellow', LAB_TECHNICIAN: 'blue', PHARMACIST: 'green',
}

export default function Badge({ label, color, status, className = '' }) {
  const variant = color || statusMap[status] || statusMap[label] || 'gray'
  const cls = variants[variant] || variants.gray
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${cls} ${className}`}>
      {label ?? status}
    </span>
  )
}
