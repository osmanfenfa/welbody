// Training courses: the admin builds a course (a PDF and a link), gives it to nurses, and a
// nurse works through it and gets a certificate.
import { test, expect, request as apiRequest } from '@playwright/test'

const API = `http://127.0.0.1:${process.env.E2E_API_PORT || '8011'}`
const PASSWORD = 'river-lantern-meadow-42'
const tag = `t${Date.now().toString(36)}`
const SHOTS = process.env.E2E_SHOTS

async function setUpHospital() {
  const api = await apiRequest.newContext({ baseURL: API })
  const signup = await api.post('/admin/signup', {
    data: { hospital_name: `E2E Training ${tag}`, username: `admin_${tag}`, password: PASSWORD, full_name: 'Training Admin' },
  })
  expect(signup.status(), await signup.text()).toBe(201)
  const admin = { Authorization: `Bearer ${(await signup.json()).access_token}` }
  const nurse = `nurse_${tag}`
  const r = await api.post('/admin/users', { headers: admin, data: { username: nurse, password: PASSWORD, role: 'NURSE', full_name: 'Nurse Kamara' } })
  expect(r.status(), await r.text()).toBe(201)
  await api.dispose()
  return { admin: `admin_${tag}`, nurse }
}

async function signIn(browser, username) {
  const context = await browser.newContext()
  const page = await context.newPage()
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/dashboard/)
  return page
}

test('admin builds a course and a nurse completes it', async ({ browser }) => {
  const staff = await setUpHospital()

  let page = await signIn(browser, staff.admin)
  await page.goto('/training')
  await page.getByRole('button', { name: 'New course' }).click()
  const form = page.getByRole('dialog', { name: 'New course' })
  await form.getByLabel('Course title').fill('Infection prevention and control')
  await form.getByLabel('What staff will learn').fill('Hand hygiene, gloves and safe sharps.')
  await form.getByLabel('Nurses').check()
  await form.getByLabel('Days to finish').fill('14')
  await form.getByLabel('Valid for (months)').fill('24')
  await form.getByRole('button', { name: 'Save' }).click()
  await expect(page).toHaveURL(/\/training\/CRS-/)

  await page.getByRole('button', { name: 'PDF or PowerPoint' }).click()
  let dialog = page.getByRole('dialog', { name: 'Add a PDF or PowerPoint' })
  await dialog.getByLabel('File').setInputFiles({ name: 'hand-hygiene.pdf', mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF') })
  await dialog.getByLabel('Title').fill('Hand hygiene guide')
  await dialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('cell', { name: 'Hand hygiene guide', exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Link', exact: true }).click()
  dialog = page.getByRole('dialog', { name: 'Add a link' })
  await dialog.getByLabel('Address').fill('https://www.who.int/health-topics/infection-prevention-and-control')
  await dialog.getByLabel('Title').fill('WHO: infection prevention')
  await dialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('cell', { name: 'WHO: infection prevention', exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Published. Given to 1 staff member.')).toBeVisible()
  await expect(page.getByText('Nurse Kamara', { exact: true })).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/training-admin.png`, fullPage: true })

  page = await signIn(browser, staff.nurse)
  await page.goto('/training')
  await page.getByText('Infection prevention and control', { exact: true }).click()
  await expect(page.getByText('0 of 2 done')).toBeVisible()
  const finish = page.getByRole('button', { name: /Finish every part/ })
  await expect(finish).toBeDisabled()
  await page.getByRole('button', { name: 'I have read it' }).first().click()
  await expect(page.getByText('1 of 2 done')).toBeVisible()
  await page.getByRole('button', { name: 'I have read it' }).click()
  await expect(page.getByText('2 of 2 done')).toBeVisible()
  await page.getByRole('button', { name: 'Complete the course' }).click()
  await expect(page.getByRole('button', { name: 'Certificate (PDF)' })).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/training-nurse.png`, fullPage: true })

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Certificate (PDF)' }).click()
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/)

  // The finished course now shows in the nurse's licences and training.
  await page.goto('/credentials')
  await expect(page.getByRole('cell', { name: /^Infection prevention and control/ }).first()).toBeVisible()
  await expect(page.getByText('Valid', { exact: true })).toBeVisible()
})
