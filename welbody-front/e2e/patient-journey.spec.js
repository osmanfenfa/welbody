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
  staff.ADMIN = `admin_${tag}`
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

  await test.step('triage registers the patient emergency-first, then completes the record', async () => {
    const { page, context } = await signIn(browser, staff.TRIAGE)
    await page.goto('/patients/register')
    await page.getByLabel('First name').fill('Aminata')
    await page.getByLabel('Last name').fill('Kamara')
    await page.getByRole('button', { name: 'Female', exact: true }).click()
    await page.getByLabel('Age', { exact: true }).fill('34')
    await page.getByLabel('Presenting complaint').fill('Fever for three days')
    // A temperature typed in °F is refused, with the reason next to the field.
    await page.getByLabel('Temp').fill('101.2')
    await page.getByRole('button', { name: 'Register and send to queue' }).click()
    await expect(page.getByRole('alert')).toHaveText('Check these answers: Temperature: 101.2 looks like °F; enter it in °C (normal is about 37).')
    await expect(page.getByLabel('Temp')).toHaveAttribute('aria-invalid', 'true')
    await expect(page.getByText('101.2 looks like °F; enter it in °C (normal is about 37)', { exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Patient registered' })).toHaveCount(0)
    await page.getByLabel('Temp').fill('38.9')
    await expect(page.getByLabel('Temp')).not.toHaveAttribute('aria-invalid', 'true')
    await page.getByLabel('Pulse').fill('112')
    await page.getByLabel('Resp. rate').fill('22')
    // TEWS 6 (temperature 2, pulse 2, respiratory rate 2): SATS suggests orange.
    await expect(page.getByText('SATS suggests')).toBeVisible()
    await expect(page.getByRole('radio', { name: /Orange/ })).toHaveAttribute('aria-checked', 'true')
    await page.getByRole('button', { name: 'Register and send to queue' }).click()
    await expect(page.getByRole('heading', { name: 'Patient registered' })).toBeVisible()
    await expect(page.getByText('Orange · Very Urgent')).toBeVisible()
    patientId = (await page.locator('p.font-mono').innerText()).trim()
    expect(patientId).not.toBe('')

    await page.getByRole('button', { name: 'Complete the record' }).click()
    await expect(page).toHaveURL(new RegExp(`/patients/${patientId}\\?tab=record`))
    const allergies = page.locator('section', { has: page.getByRole('heading', { name: 'Allergies', exact: true }) })
    await allergies.getByRole('button', { name: 'Add' }).click()
    const add = page.getByRole('dialog', { name: 'Add to allergies' })
    await add.getByLabel('Allergen').fill('Penicillin')
    await add.getByLabel('Severity').selectOption('Severe')
    await add.getByRole('button', { name: 'Add', exact: true }).click()
    await expect(add).toBeHidden()
    await expect(page.getByText('Penicillin').first()).toBeVisible()

    const kin = page.locator('section', { has: page.getByRole('heading', { name: 'Next of kin and emergency contact' }) })
    await kin.getByRole('button', { name: 'Record', exact: true }).click()
    await kin.getByLabel('Next of kin name').fill('Fatmata Kamara')
    await kin.getByLabel('Relationship').selectOption('Sister')
    await kin.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(kin.getByText('Fatmata Kamara')).toBeVisible()
    await context.close()
  })

  await test.step('the doctor consults, orders a test and prescribes', async () => {
    const { page, context } = await signIn(browser, staff.DOCTOR)
    await page.goto(`/patients/${patientId}`)
    await expect(page.getByText('Aminata').first()).toBeVisible()
    await expect(page.getByText('Allergies: Penicillin (Severe)')).toBeVisible()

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
    // The patient is allergic to penicillin: the doctor is warned and must give a reason.
    await expect(rx.getByText(/Allergy: .*Penicillin/)).toBeVisible()
    await rx.getByLabel('Reason for prescribing despite the warning').fill('Allergy was a mild rash in childhood; patient monitored')
    await rx.getByRole('button', { name: 'Prescribe anyway' }).click()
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

  await test.step('the admin sees everyone who worked on the patient, without clinical notes', async () => {
    const { page, context } = await signIn(browser, staff.ADMIN)
    await page.goto(`/admin/patients/${patientId}`)
    const involved = page.locator('section', { has: page.getByRole('heading', { name: /Staff involved/ }) })
    for (const action of ['Registered the patient', 'Consultation', 'Performed a lab test', 'Dispensed medication']) {
      await expect(involved.getByText(action).first()).toBeVisible()
    }
    await expect(page.getByText('Malaria, uncomplicated')).toHaveCount(0)
    await context.close()
  })
})
