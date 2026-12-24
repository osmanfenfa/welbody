// Coloured text, no background "card".
const variants = {
  green:  'text-green-700',
  red:    'text-red-600',
  yellow: 'text-yellow-700',
  blue:   'text-blue-700',
  purple: 'text-purple-700',
  gray:   'text-slate-500',
  teal:   'text-teal-700',
  orange: 'text-orange-600',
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
    <span className={`inline-flex items-center text-xs font-semibold ${cls} ${className}`}>
      {label ?? status}
    </span>
  )
}
