// Hospital operations: rota, leave, announcements, credentials, workload, wards, handover,
// tasks, notifications, free care, stock forecast, equipment, the doctor's results.
import client from './client'

// Rota and attendance
export const getRota = (start, days = 7) => client.get('/rota', { params: { start, days } })
export const getMyRota = () => client.get('/rota/mine')
export const addShifts = (d) => client.post('/rota/shifts', d)
export const updateShift = (id, d) => client.put(`/rota/shifts/${id}`, d)
export const deleteShift = (id) => client.delete(`/rota/shifts/${id}`)
export const clockIn = (id) => client.post(`/rota/shifts/${id}/clock-in`)
export const clockOut = (id) => client.post(`/rota/shifts/${id}/clock-out`)
export const getAttendance = (date) => client.get('/rota/attendance', { params: { date } })
export const requestSwap = (id, d) => client.post(`/rota/shifts/${id}/swap`, d)
export const respondSwap = (id, accept) => client.post(`/rota/swaps/${id}/respond`, { accept })
export const cancelSwap = (id) => client.post(`/rota/swaps/${id}/cancel`)
export const getSwaps = () => client.get('/rota/swaps')
export const decideSwap = (id, approve) => client.post(`/rota/swaps/${id}/decide`, { approve })

// Leave
export const requestLeave = (d) => client.post('/leave', d)
export const myLeave = () => client.get('/leave/mine')
export const allLeave = (status) => client.get('/leave', { params: status ? { status } : {} })
export const decideLeave = (id, approve, note) => client.post(`/leave/${id}/decide`, { approve, note })
export const cancelLeave = (id) => client.post(`/leave/${id}/cancel`)

// Announcements
export const getAnnouncements = () => client.get('/announcements')
export const sendAnnouncement = (d) => client.post('/announcements', d)
export const markAnnouncementRead = (id) => client.post(`/announcements/${id}/read`)
export const getReceipts = (id) => client.get(`/announcements/${id}/receipts`)
export const deleteAnnouncement = (id) => client.delete(`/announcements/${id}`)

// Licences and training
export const myCredentials = () => client.get('/credentials/mine')
export const allCredentials = () => client.get('/credentials')
export const addCredential = (d) => client.post('/credentials', d)
export const updateCredential = (id, d) => client.put(`/credentials/${id}`, d)
export const deleteCredential = (id) => client.delete(`/credentials/${id}`)
export const myCredentialsPdf = () => client.get('/credentials/mine/pdf', { responseType: 'blob' })
export const staffCredentialsPdf = (userId) => client.get(`/credentials/staff/${userId}/pdf`, { responseType: 'blob' })
export const credentialPdf = (id) => client.get(`/credentials/${id}/pdf`, { responseType: 'blob' })

// Workload
export const getWorkload = () => client.get('/workload')
export const setTriageLead = (userId, isLead) => client.put(`/workload/staff/${userId}/triage-lead`, { is_triage_lead: isLead })

// Wards and beds
export const getWardBoard = () => client.get('/wards/board')
export const addWard = (d) => client.post('/wards', d)
export const addBeds = (wardId, labels) => client.post(`/wards/${wardId}/beds`, { labels })
export const deleteWard = (wardId) => client.delete(`/wards/${wardId}`)
export const setBedStatus = (bedId, status) => client.put(`/wards/beds/${bedId}/status`, { status })
export const admitToBed = (bedId, d) => client.post(`/wards/beds/${bedId}/admit`, d)
export const markReady = (bedId, ready) => client.post(`/wards/beds/${bedId}/ready`, { ready })
export const dischargeBed = (bedId, outcome) => client.post(`/wards/beds/${bedId}/discharge`, { outcome })
export const moveBed = (bedId, toBedId) => client.post(`/wards/beds/${bedId}/move`, { to_bed_id: toBedId })

// Handover
export const getHandover = (params) => client.get('/handover', { params })
export const writeHandover = (d) => client.post('/handover', d)
export const acknowledgeHandover = (id) => client.post(`/handover/${id}/acknowledge`)

// Tasks and notifications
export const getTasks = (scope = 'mine') => client.get('/tasks', { params: { scope } })
export const addTask = (d) => client.post('/tasks', d)
export const taskAssignees = () => client.get('/tasks/assignees')
export const taskDone = (id) => client.post(`/tasks/${id}/done`)
export const taskCancel = (id) => client.post(`/tasks/${id}/cancel`)
export const getNotifications = (params) => client.get('/notifications', { params })
export const readNotification = (id) => client.post(`/notifications/${id}/read`)
export const readAllNotifications = () => client.post('/notifications/read-all')

// Free care
export const freeCareProgrammes = () => client.get('/free-care/programmes')
export const patientFreeCare = (pid) => client.get(`/free-care/patients/${pid}`)
export const enrolFreeCare = (pid, d) => client.post(`/free-care/patients/${pid}/enrol`, d)
export const endFreeCare = (id) => client.post(`/free-care/enrolments/${id}/end`)
export const freeCareClaims = (month) => client.get('/free-care/claims', { params: { month } })
export const freeCareClaimsCsv = (month) => client.get('/free-care/claims.csv', { params: { month }, responseType: 'blob' })

// Stock forecast, equipment, results
export const stockForecast = (windowDays = 30) => client.get('/stock/forecast', { params: { window_days: windowDays } })
export const listEquipment = () => client.get('/equipment')
export const equipmentDetail = (id) => client.get(`/equipment/${id}`)
export const addEquipment = (d) => client.post('/equipment', d)
export const updateEquipment = (id, d) => client.put(`/equipment/${id}`, d)
export const deleteEquipment = (id) => client.delete(`/equipment/${id}`)
export const reportFault = (id, d) => client.post(`/equipment/${id}/faults`, d)
export const recordService = (id, d) => client.post(`/equipment/${id}/service`, d)
export const getSupport = () => client.get('/support')
export const myLabResults = (days = 14) => client.get('/doctor/lab-results', { params: { days } })
