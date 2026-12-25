// Features the Super Admin can switch off for a hospital (server: app/core/features.py).
// The server refuses their requests; the lists here only hide the pages and buttons.
const PAGES = [
  ['/appointments', 'appointments'],
  ['/lab', 'lab'], ['/admin/lab-tests', 'lab'],
  ['/pharmacy', 'pharmacy'], ['/drugs', 'pharmacy'], ['/stock', 'pharmacy'],
  ['/wards', 'wards'], ['/handover', 'wards'],
  ['/rota', 'rota'], ['/leave', 'rota'],
  ['/tasks', 'tasks'],
  ['/announcements', 'announcements'],
  ['/training', 'training'],
  ['/credentials', 'credentials'],
  ['/free-care', 'free_care'],
  ['/equipment', 'equipment'],
  ['/admin/id-cards', 'id_cards'],
  ['/feedback', 'feedback'], ['/admin/feedback', 'feedback'],
  ['/admin/export', 'data_export'],
]
// Buttons for a feature that sit on other pages (the patient page mostly) ask for a permission.
const PERMISSIONS = [
  ['appointment.', 'appointments'], ['lab.request.create', 'lab'], ['handover.', 'wards'], ['bed.', 'wards'],
  ['task.', 'tasks'], ['freecare.', 'free_care'], ['fhir.', 'data_export'],
]

const isOff = (user, feature) => !!feature && !!user?.disabled_features?.includes(feature)

export const pageIsOff = (user, path) => isOff(user, PAGES.find(([p]) => path === p || path.startsWith(`${p}/`))?.[1])
export const permissionIsOff = (user, permission) => isOff(user, PERMISSIONS.find(([p]) => permission.startsWith(p))?.[1])
