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
  await form.getByLabel('Course code').fill('IPC')
  await form.getByLabel('Category').selectOption('Infection prevention and control')
  await form.getByLabel('Description').fill('Hand hygiene, gloves and safe sharps.')
  await form.getByLabel('Nurses').check()
  await form.getByLabel('Days to finish').fill('14')
  await form.getByLabel('Valid for (months)').fill('24')
  await form.getByRole('button', { name: 'Save' }).click()
  await expect(page).toHaveURL(/\/training\/CRS-/)

  // Module 1: a PDF and a link.
  await page.getByRole('button', { name: 'PDF or PowerPoint' }).click()
  let dialog = page.getByRole('dialog', { name: 'Add a PDF or PowerPoint' })
  await dialog.getByLabel('File').setInputFiles({ name: 'hand-hygiene.pdf', mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF') })
  await dialog.getByLabel('Title').fill('Hand hygiene guide')
  await dialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('cell', { name: /^Hand hygiene guide/ })).toBeVisible()

  await page.getByRole('button', { name: 'Link', exact: true }).click()
  dialog = page.getByRole('dialog', { name: 'Add a link' })
  await dialog.getByLabel('Address').fill('https://www.who.int/health-topics/infection-prevention-and-control')
  await dialog.getByLabel('Title').fill('WHO: infection prevention')
  await dialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('cell', { name: /^WHO: infection prevention/ })).toBeVisible()

  // A one-question quiz for the module.
  await page.getByRole('button', { name: 'Add module quiz' }).click()
  const quiz = page.getByRole('dialog', { name: 'Module 1 quiz' })
  await quiz.getByRole('button', { name: 'Add question' }).click()
  const question = page.getByRole('dialog', { name: 'Add question' })
  await question.getByLabel('Question').fill('How long should a hand rub take?')
  await question.getByLabel('Answer 1', { exact: true }).fill('5 seconds')
  await question.getByLabel('Answer 2', { exact: true }).fill('20 to 30 seconds')
  await question.getByLabel('Answer 2 is right').check()
  await question.getByRole('button', { name: 'Save' }).click()
  await expect(quiz.getByText('Questions (1)')).toBeVisible()
  await quiz.getByRole('button', { name: 'Done' }).click()

  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Published. Given to 1 staff member.')).toBeVisible()
  await expect(page.getByText('Nurse Kamara', { exact: true })).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/training-admin.png`, fullPage: true })

  page = await signIn(browser, staff.nurse)
  await page.goto('/training')
  await page.getByText('Infection prevention and control', { exact: true }).click()
  await expect(page.getByText('0% of the required parts done', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Not finished yet' })).toBeDisabled()
  // Parts go in order: the link waits for the guide.
  await expect(page.getByText(/Finish "Hand hygiene guide" first/)).toBeVisible()
  await page.getByRole('button', { name: 'I have read it' }).click()
  await expect(page.getByText('50% of the required parts done', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'I have read it' }).click()
  await expect(page.getByText('100% of the required parts done', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Start', exact: true }).click()
  const run = page.getByRole('dialog', { name: 'Module 1 quiz' })
  await run.getByLabel('20 to 30 seconds').check()
  await run.getByRole('button', { name: 'Send answers' }).click()
  await expect(run.getByText('Passed: 100%')).toBeVisible()
  await run.getByRole('button', { name: 'Back to the course' }).click()

  await page.getByRole('button', { name: 'Complete the course' }).click()
  await expect(page.getByRole('button', { name: 'Certificate (PDF)' })).toBeVisible()
  await expect(page.getByText(/Certificate no\. IPC-/)).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/training-nurse.png`, fullPage: true })

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Certificate (PDF)' }).click()
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/)

  // Anyone can check the certificate from its link, without signing in.
  const verifyUrl = new URL(await page.getByRole('link', { name: 'check it online' }).getAttribute('href'))
  const outsider = await (await browser.newContext()).newPage()
  await outsider.goto(verifyUrl.pathname)
  await expect(outsider.getByText('This certificate is genuine and valid.')).toBeVisible()
  await expect(outsider.getByText('Nurse Kamara')).toBeVisible()

  // The finished course now shows in the nurse's licences and training.
  await page.goto('/credentials')
  await expect(page.getByRole('cell', { name: /^Infection prevention and control/ }).first()).toBeVisible()
  await expect(page.getByText('Valid', { exact: true })).toBeVisible()
})
