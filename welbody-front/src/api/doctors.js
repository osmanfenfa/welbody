import client from './client'
export const getDoctorPatients      = (p) => client.get('/doctor/patients', { params: p })
export const getDoctorPatient       = (id) => client.get(`/doctor/patients/${id}`)
export const createConsultation     = (pid, d) => client.post(`/doctor/patients/${pid}/consultations`, d)
export const listConsultations      = (pid) => client.get(`/doctor/patients/${pid}/consultations`)
export const createLabRequest       = (pid, d) => client.post(`/doctor/patients/${pid}/lab-requests`, d)
// Several tests in one order: { test_type_ids, other_tests, priority, clinical_indication }
export const createLabRequests      = (pid, d) => client.post(`/doctor/patients/${pid}/lab-requests/batch`, d)
export const listLabRequests        = (pid) => client.get(`/doctor/patients/${pid}/lab-requests`)
export const listLabResults         = (pid) => client.get(`/doctor/patients/${pid}/lab-results`)
export const createPrescription     = (pid, d) => client.post(`/doctor/patients/${pid}/prescriptions`, d)
export const checkPrescription      = (pid, d) => client.post(`/doctor/patients/${pid}/prescriptions/check`, d)
export const listPrescriptions      = (pid) => client.get(`/doctor/patients/${pid}/prescriptions`)
export const createAssignment       = (pid, d) => client.post(`/doctor/patients/${pid}/assignments`, d)
export const listAssignments        = (pid) => client.get(`/doctor/patients/${pid}/assignments`)
export const getPatientReport       = (pid) => client.get(`/doctor/patients/${pid}/report`, { responseType: 'blob' })
// Break-glass: open a record outside your care team, with a reason (audited, admin alerted).
export const requestEmergencyAccess = (pid, reason) => client.post(`/doctor/patients/${pid}/emergency-access`, { reason })
// HL7 FHIR R4 Bundle of the whole record, for another hospital or a national system.
export const exportFhir = (pid) => client.get(`/fhir/Patient/${pid}/$everything`, { responseType: 'blob' })
