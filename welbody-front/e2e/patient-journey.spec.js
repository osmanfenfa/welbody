// One patient through the whole hospital, in a real browser:
// triage registers and triages -> doctor consults, orders a test and prescribes
// -> the lab completes the test (it must show under Completed) -> pharmacy dispenses.
import { test, expect, request as apiRequest } from '@playwright/test'

const API = `http://127.0.0.1:${process.env.E2E_API_PORT || '8011'}`
const PASSWORD = 'river-lantern-meadow-42'
const tag = Date.now().toString(36)

async function setUpHospital() {
  const api = await apiRequest.newContext({ baseURL: API })
  const signup = await api.post('/admin/signup', {
    data: { hospital_name: `E2E Hospital ${tag}`, username: `admin_${tag}`, password: PASSWORD, full_name: 'E2E Admin' },
  })
  expect(signup.status(), await signup.text()).toBe(201)
  const admin = { Authorization: `Bearer ${(await signup.json()).access_token}` }

  const staff = {}
  for (const [role, name] of [['TRIAGE', 'Fatmata Triage'], ['DOCTOR', 'Dr Sesay'], ['LAB_TECHNICIAN', 'Ibrahim Lab'], ['PHARMACIST', 'Mariama Pharmacy']]) {
    const username = `${role.toLowerCase()}_${tag}`
    const r = await api.post('/admin/users', { headers: admin, data: { username, password: PASSWORD, role, full_name: name } })
    expect(r.status(), await r.text()).toBe(201)
    staff[role] = username
  }
  const drug = await api.post('/pharmacy/drugs', {
    headers: admin,
    data: { name: 'Amoxicillin', strength: '500mg', formulation: 'capsule', quantity_in_stock: 100, reorder_level: 10 },
  })
  expect(drug.status(), await drug.text()).toBe(201)
  await api.dispose()
  return staff
}

async function signIn(browser, username) {
  const context = await browser.newContext()
  const page = await context.newPage()
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/dashboard/)
  return { page, context }
}

test('a patient goes from registration to the pharmacy', async ({ browser }) => {
  const staff = await setUpHospital()
  let patientId

  await test.step('triage registers and triages the patient', async () => {
    const { page, context } = await signIn(browser, staff.TRIAGE)
    await page.goto('/patients/register')
    await page.getByLabel('First name').fill('Aminata')
    await page.getByLabel('Last name').fill('Kamara')
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByRole('button', { name: 'Urgent' }).click()
    await page.getByLabel('Chief complaint').fill('Fever for three days')
    await page.getByLabel('Temperature').fill('38.9')
    await page.getByRole('button', { name: 'Register', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Patient registered' })).toBeVisible()
    patientId = (await page.locator('p.font-mono').innerText()).trim()
    expect(patientId).not.toBe('')
    await context.close()
  })

  await test.step('the doctor consults, orders a test and prescribes', async () => {
    const { page, context } = await signIn(browser, staff.DOCTOR)
    await page.goto(`/patients/${patientId}`)
    await expect(page.getByText('Aminata').first()).toBeVisible()

    await page.getByRole('button', { name: 'Consultations' }).click()
    await page.getByRole('button', { name: 'Add Consultation' }).click()
    const consult = page.getByRole('dialog', { name: 'New consultation' })
    await consult.getByLabel('Diagnosis').fill('Malaria, uncomplicated')
    await consult.getByRole('button', { name: 'Save' }).click()
    await expect(consult).toBeHidden()
    await expect(page.getByText('Malaria, uncomplicated')).toBeVisible()

    await page.getByRole('button', { name: 'Lab', exact: true }).click()
    await page.getByRole('button', { name: 'Request tests' }).click()
    const lab = page.getByRole('dialog', { name: 'Request lab tests' })
    await lab.getByPlaceholder('Search tests').fill('Complete Blood')
    await lab.getByLabel(/Complete Blood Count/).check()
    await lab.getByRole('button', { name: 'Request 1 test' }).click()
    await expect(lab).toBeHidden()

    await page.getByRole('button', { name: 'Prescriptions' }).click()
    await page.getByRole('button', { name: 'Add Prescription' }).click()
    const rx = page.getByRole('dialog', { name: 'New prescription' })
    await rx.getByPlaceholder('Start typing').fill('Amoxicillin')
    await rx.getByLabel('Dose').fill('500mg')
    await rx.getByLabel('Quantity').fill('21')
    await rx.getByRole('button', { name: 'Prescribe' }).click()
    await expect(rx).toBeHidden()
    await expect(page.getByText('Amoxicillin').first()).toBeVisible()
    await context.close()
  })

  await test.step('the lab completes the test and it shows under Completed', async () => {
    const { page, context } = await signIn(browser, staff.LAB_TECHNICIAN)
    await page.goto('/lab')
    const row = page.locator('div.px-5.py-4', { hasText: patientId })
    await expect(row).toBeVisible()
    await row.getByRole('button', { name: 'Start' }).click()

    await page.getByRole('button', { name: /^In Progress/ }).click()
    await page.locator('div.px-5.py-4', { hasText: patientId }).getByRole('button', { name: 'Submit Result' }).click()
    const form = page.getByRole('dialog', { name: 'Lab result' })
    await form.getByRole('textbox', { name: 'Result', exact: true }).fill('Hb 12.1 g/dL, WBC normal')
    await form.getByRole('button', { name: 'Submit result' }).click()
    await expect(form).toBeHidden()

    await page.getByRole('button', { name: /^Completed/ }).click()
    const done = page.locator('div.px-5.py-4', { hasText: patientId })
    await expect(done).toBeVisible()
    await expect(done.getByText('Hb 12.1 g/dL, WBC normal')).toBeVisible()
    await context.close()
  })

  await test.step('the pharmacy dispenses the medicine', async () => {
    const { page, context } = await signIn(browser, staff.PHARMACIST)
    await page.goto('/pharmacy')
    await page.getByRole('button', { name: 'Dispense', exact: true }).first().click()
    await expect(page.getByText(/Dispensed 21 × Amoxicillin to Aminata/)).toBeVisible()
    await context.close()
  })
})
