import { Ban, CheckCircle2, CirclePause, CirclePlay, XCircle } from 'lucide-react'

export const STATUS = {
  pending: { label: 'Waiting for approval', tone: 'amber' },
  active: { label: 'Active', tone: 'green' },
  suspended: { label: 'Suspended', tone: 'orange' },
  deactivated: { label: 'Deactivated', tone: 'slate' },
  rejected: { label: 'Rejected', tone: 'red' },
}

const LOCKED_OUT = 'Everyone at this hospital is signed out at once and cannot open any patient record until you reactivate it. Tell the hospital first. Nothing is deleted.'

export const ACTIONS = {
  approve: { label: 'Approve', icon: CheckCircle2, button: 'btn-primary', note: 'The hospital can sign in at once.' },
  reject: { label: 'Reject', icon: XCircle, button: 'btn-secondary text-red-600', reason: true, note: 'The hospital cannot sign in. You can still approve it later.' },
  suspend: { label: 'Suspend', icon: CirclePause, button: 'btn-secondary text-orange-600', reason: true, warning: LOCKED_OUT },
  deactivate: { label: 'Deactivate', icon: Ban, button: 'btn-secondary text-red-600', reason: true, warning: LOCKED_OUT },
  reactivate: { label: 'Reactivate', icon: CirclePlay, button: 'btn-primary', note: 'Staff can sign in again at once.' },
}

const EVENTS = {
  PLATFORM_ADMIN_CREATED: 'Super Admin created',
  PLATFORM_HOSPITAL_EDITED: 'Details edited',
  PLATFORM_HOSPITAL_ACTIVE: 'Approved or reactivated',
  PLATFORM_HOSPITAL_REJECTED: 'Rejected',
  PLATFORM_HOSPITAL_SUSPENDED: 'Suspended',
  PLATFORM_HOSPITAL_DEACTIVATED: 'Deactivated',
  PLATFORM_FEATURES_CHANGED: 'Features changed',
}
export const eventLabel = (type) => EVENTS[type] || type
export const roleLabel = (role) => role.toLowerCase().replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
