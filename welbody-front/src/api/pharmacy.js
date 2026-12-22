import client from './client'
export const listDrugs          = (p) => client.get('/pharmacy/drugs', { params: p })
export const createDrug         = (d) => client.post('/pharmacy/drugs', d)
export const updateDrugStock    = (id, d) => client.put(`/pharmacy/drugs/${id}/stock`, d)
export const getPatientMeds     = (pid) => client.get(`/pharmacy/patients/${pid}/medications`)
export const dispensePrescription = (id) => client.post(`/pharmacy/prescriptions/${id}/dispense`)
export const prescriptionQueue = (p) => client.get('/pharmacy/prescriptions', { params: p })
export const pharmacySummary   = () => client.get('/pharmacy/summary')
export const getFormulary      = (p) => client.get('/pharmacy/formulary', { params: p })
