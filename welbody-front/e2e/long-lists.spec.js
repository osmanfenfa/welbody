// A long server-side list: 20 at a time, and every record can be reached, also past the
// first 100 the page fetches.
import { expect, request, test } from '@playwright/test'

const API = `http://127.0.0.1:${process.env.E2E_API_PORT || '8011'}`
const PASSWORD = 'correct-horse-battery'

test('see more reaches the oldest record', async ({ page }) => {
  const tag = Date.now().toString(36)
  const api = await request.newContext({ baseURL: API })
  const signup = await api.post('/admin/signup', {
    data: { hospital_name: `E2E Lists ${tag}`, username: `admin_${tag}`, password: PASSWORD, full_name: 'List Admin' },
  })
  expect(signup.status(), await signup.text()).toBe(201)
  const admin = { Authorization: `Bearer ${(await signup.json()).access_token}` }
  const nurse = { username: `nurse_${tag}`, password: PASSWORD }
  const added = await api.post('/admin/users', { headers: admin, data: { ...nurse, role: 'NURSE', full_name: 'Nurse Kamara' } })
  expect(added.status(), await added.text()).toBe(201)
  const headers = { Authorization: `Bearer ${(await (await api.post('/auth/login', { data: nurse })).json()).access_token}` }
  for (let n = 1; n <= 115; n += 1) {
    const r = await api.post('/feedback', { headers, data: { category: 'suggestion', subject: `Idea number ${n}`, message: 'More chairs please' } })
    expect(r.status(), await r.text()).toBe(201)
  }
  await api.dispose()

  await page.goto('/login')
  await page.getByLabel('Username').fill(`admin_${tag}`)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/dashboard/)
  await page.goto('/admin/feedback')

  const items = page.getByText(/^Idea number \d+$/)
  await expect(items).toHaveCount(20)
  await expect(items.first()).toHaveText('Idea number 115')
  for (const left of [95, 75, 55, 35, 15]) await page.getByRole('button', { name: `See more (${left} left)` }).click()
  await expect(items).toHaveCount(115)
  await expect(items.last()).toHaveText('Idea number 1')
  await expect(page.getByRole('button', { name: /See more/ })).toHaveCount(0)

  await page.getByRole('button', { name: 'Show less' }).click()
  await expect(items).toHaveCount(20)
  await page.getByRole('button', { name: 'resolved' }).click()
  await expect(items).toHaveCount(0)
})
