// Shared names and colours for the training pages.
export const STATE_TONE = {
  Completed: 'green', Overdue: 'red', 'In progress': 'blue', 'Not started': 'slate', 'Awaiting approval': 'amber',
  Withdrawn: 'slate',
}
export const STATUS_TONE = { Draft: 'slate', Published: 'green', Unpublished: 'amber', Archived: 'slate' }
export const CERT_TONE = { Active: 'green', Expired: 'amber', Revoked: 'red' }
export const ROLE_NAMES = {
  DOCTOR: 'Doctors', ATTENDING_DOCTOR: 'Attending doctors', NURSE: 'Nurses', SURGEON: 'Surgeons',
  TRIAGE: 'Triage officers', LAB_TECHNICIAN: 'Lab technicians', PHARMACIST: 'Pharmacists',
}
export const UNLOCK_NAMES = {
  immediate: 'Open straight away', after_previous: 'After the previous module', scheduled: 'On a date',
}
export const KIND_NAMES = {
  pdf: 'PDF', ppt: 'PowerPoint', video: 'Video', audio: 'Audio', image: 'Picture', link: 'Link', text: 'Reading',
}
export const QUESTION_KINDS = { single: 'One answer', multiple: 'Several answers', true_false: 'True or false' }

export const minutes = (s) => (s ? `${Math.max(1, Math.round(s / 60))} min` : '')
export const sizeText = (n) => (n ? (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`) : '')
export const audienceText = (c, departments = {}) => {
  if (c.all_staff) return 'All staff'
  const parts = [...(c.audience || []).map(r => ROLE_NAMES[r] || r), ...(c.departments || []).map(d => departments[d] || 'a department')]
  return parts.length ? parts.join(', ') : 'Named people'
}
