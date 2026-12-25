// The Super Admin: signs in with two steps, switches a feature off, suspends a hospital and
// reactivates it. The hospital's staff feel each change.
import { createHmac } from 'node:crypto'
import { test, expect, request as apiRequest } from '@playwright/test'

const API = `http://127.0.0.1:${process.env.E2E_API_PORT || '8011'}`
const PASSWORD = 'river-lantern-meadow-42'
const tag = `s${Date.now().toString(36)}`
const SHOTS = process.env.E2E_SHOTS

function totp(secret) {
  const bits = [...secret.trim()].map(c => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('')
  const key = Buffer.from(bits.match(/.{8}/g).map(b => parseInt(b, 2)))
  const step = Buffer.alloc(8)
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)))
  const h = createHmac('sha1', key).update(step).digest()
  return String((h.readUInt32BE(h[19] & 15) & 0x7fffffff) % 1e6).padStart(6, '0')
}

async function fillSignIn(page, username) {
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

const shot = (page, name) => (SHOTS ? page.screenshot({ path: `${SHOTS}/${name}.png` }) : null)

test('super admin controls a hospital', async ({ browser }) => {
  const name = `E2E Clinic ${tag}`
  const api = await apiRequest.newContext({ baseURL: API })
  const signup = await api.post('/admin/signup', { data: { hospital_name: name, username: `adm_${tag}`, password: PASSWORD, full_name: 'Clinic Admin' } })
  expect(signup.status(), await signup.text()).toBe(201)
  await api.dispose()

  const root = await (await browser.newContext()).newPage()
  await fillSignIn(root, 'e2e_root')
  await root.locator('code').filter({ hasText: /[A-Z2-7]{32}/ }).waitFor()
  await root.getByLabel(/code/i).fill(totp(await root.locator('code').innerText()))
  await root.locator('button[type=submit]').click()
  await root.getByRole('button', { name: /saved/i }).click()
  await expect(root).toHaveURL(/\/platform$/)
  await expect(root).toHaveTitle('Welbody')
  await root.goto('/patients') // no other pages for this role
  await expect(root).toHaveURL(/\/platform$/)
  await root.getByLabel('Search hospitals').fill(name)
  await expect(root.getByRole('row')).toHaveCount(2)
  await shot(root, 'platform-list')
  await root.getByRole('link', { name }).click()

  await root.getByRole('button', { name: 'Edit details' }).click()
  await root.getByRole('dialog').getByLabel('Phone').fill('+232 76 111 222')
  await root.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expect(root.getByText('+232 76 111 222', { exact: true })).toBeVisible()

  await root.getByRole('switch', { name: 'Appointments' }).click()
  await root.getByRole('switch', { name: 'Data export' }).click()
  await root.getByRole('button', { name: 'Save features' }).click()
  await expect(root.getByText('Switched off: Appointments, Data export')).toBeVisible()
  await expect(root.getByRole('switch', { name: 'Appointments' })).toHaveAttribute('aria-checked', 'false')
  await shot(root, 'platform-hospital')

  const admin = await (await browser.newContext()).newPage()
  const refused = []
  admin.on('response', r => { if (r.status() === 403) refused.push(r.url()) })
  await fillSignIn(admin, `adm_${tag}`)
  await expect(admin).toHaveURL(/\/dashboard/)
  await expect(admin.getByRole('link', { name: 'Staff Users' })).toBeVisible()
  await expect(admin.getByText('Active Staff')).toBeVisible()
  await expect(admin.getByRole('link', { name: 'Appointments' })).toHaveCount(0)
  await expect(admin.getByRole('link', { name: /Export/ })).toHaveCount(0)
  await admin.goto('/appointments')
  await expect(admin).toHaveURL(/\/dashboard/)
  expect(refused).toEqual([])

  await root.getByRole('button', { name: 'Suspend' }).click()
  const dialog = root.getByRole('dialog', { name: 'Suspend' })
  await expect(dialog.getByText('cannot open any patient record')).toBeVisible()
  await dialog.getByLabel('Reason').fill('Licence under review')
  await shot(root, 'platform-suspend')
  await dialog.getByRole('button', { name: 'Suspend' }).click()
  await expect(root.getByText('Suspended', { exact: true }).first()).toBeVisible()
  await admin.reload()
  await expect(admin).toHaveURL(/\/login/)
  await fillSignIn(admin, `adm_${tag}`)
  await expect(admin.getByText(/suspended\. Reason: Licence under review/)).toBeVisible()
  await shot(admin, 'suspended-login')

  await root.getByRole('button', { name: 'Reactivate' }).click()
  await root.getByRole('dialog').getByRole('button', { name: 'Reactivate' }).click()
  await expect(root.getByRole('button', { name: 'Deactivate' })).toBeVisible()
  await fillSignIn(admin, `adm_${tag}`)
  await expect(admin).toHaveURL(/\/dashboard/)

  await root.setViewportSize({ width: 360, height: 740 })
  expect(await root.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  await shot(root, 'platform-phone')
  await root.getByRole('link', { name: 'Activity' }).click()
  await expect(root.getByRole('cell', { name: /Licence under review/ }).first()).toBeVisible()

  // A new hospital: verify the email, then wait for approval (both are off on the test server,
  // so its answers are faked; the server side is in tests/test_signup_email.py).
  const visitor = await (await browser.newContext()).newPage()
  await visitor.route('**/admin/signup/email-code', r => r.fulfill({ json: { required: true, email_token: 'token-1', minutes: 15 } }))
  const created = []
  await visitor.route('**/admin/signup', r => {
    const body = r.request().postDataJSON()
    created.push(body)
    return body.email_code === '123456' ? r.fulfill({ status: 202, json: { status: 'pending', message: 'x' } })
      : r.fulfill({ status: 400, json: { detail: { code: 'email_code_wrong', message: 'That code is not right.' } } })
  })
  await visitor.goto('/signup')
  const values = { 'Hospital / clinic name': 'Kenema Clinic', 'Full name': 'Ada Min', Username: 'ada_min', Password: PASSWORD, 'Confirm password': PASSWORD }
  for (const [label, value] of Object.entries(values)) await visitor.getByLabel(label, { exact: true }).fill(value)
  await shot(visitor, 'signup')
  await visitor.locator('button[type=submit]').click()
  await expect(visitor.getByText(/real email address/)).toBeVisible() // the email is no longer optional
  await visitor.getByLabel('Email', { exact: true }).fill('ada@example.com')
  await visitor.locator('button[type=submit]').click()
  await expect(visitor.getByRole('heading', { name: 'Verify your email' })).toBeVisible()
  expect(created).toEqual([])
  await visitor.getByLabel('Code from the email').fill('111111')
  await visitor.getByRole('button', { name: 'Verify and create account' }).click()
  await expect(visitor.getByText('That code is not right.')).toBeVisible()
  await shot(visitor, 'verify')
  await visitor.getByRole('button', { name: 'Send a new code' }).click()
  await expect(visitor.getByText(/new code is on its way/)).toBeVisible()
  await visitor.getByLabel('Code from the email').fill('123456')
  await visitor.getByRole('button', { name: 'Verify and create account' }).click()
  expect(created.at(-1)).toMatchObject({ email: 'ada@example.com', email_token: 'token-1', email_code: '123456' })
  await expect(visitor.getByRole('heading', { name: 'Waiting for approval' })).toBeVisible()
  await expect(visitor.getByText(/Kenema Clinic is registered/)).toBeVisible()
  await shot(visitor, 'pending')
})
