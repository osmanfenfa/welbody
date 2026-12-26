// The app on a phone: no sidebar, a bottom bar with each role's main tasks and "More",
// and the hospital-operations screens (wards, announcements with read receipts, tasks
// that notify a colleague, equipment fault reporting).
import { test, expect, request as apiRequest } from '@playwright/test'

const API = `http://127.0.0.1:${process.env.E2E_API_PORT || '8011'}`
const PASSWORD = 'river-lantern-meadow-42'
const tag = `p${Date.now().toString(36)}`

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })

async function setUpHospital() {
  const api = await apiRequest.newContext({ baseURL: API })
  const signup = await api.post('/admin/signup', {
    data: { hospital_name: `E2E Phone ${tag}`, username: `admin_${tag}`, password: PASSWORD, full_name: 'Phone Admin' },
  })
  expect(signup.status(), await signup.text()).toBe(201)
  const admin = { Authorization: `Bearer ${(await signup.json()).access_token}` }
  const staff = { ADMIN: `admin_${tag}` }
  for (const [role, name] of [['NURSE', 'Nurse Kamara'], ['DOCTOR', 'Dr Bangura']]) {
    const username = `${role.toLowerCase()}_${tag}`
    const r = await api.post('/admin/users', { headers: admin, data: { username, password: PASSWORD, role, full_name: name } })
    expect(r.status(), await r.text()).toBe(201)
    staff[role] = username
  }
  const eq = await api.post('/equipment', { headers: admin, data: { name: 'Oxygen concentrator', location: 'Female ward' } })
  expect(eq.status(), await eq.text()).toBe(201)
  await api.dispose()
  return staff
}

async function signIn(browser, username) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  const page = await context.newPage()
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/dashboard/)
  return { page, context }
}

const bottomBar = (page) => page.getByRole('navigation', { name: 'Main navigation' })

test('hospital operations on a phone', async ({ browser }) => {
  const staff = await setUpHospital()

  // Admin: bottom bar instead of a sidebar; sets up a ward; sends an announcement.
  const admin = await signIn(browser, staff.ADMIN)
  let page = admin.page
  await expect(bottomBar(page)).toHaveCount(1)
  await expect(bottomBar(page)).toBeVisible()
  for (const name of ['Home', 'Staff', 'Rota', 'Wards', 'More']) {
    await expect(bottomBar(page).getByText(name, { exact: true })).toBeVisible()
  }
  await bottomBar(page).getByRole('link', { name: 'Wards' }).click()
  await expect(page).toHaveURL(/\/wards$/)
  await page.getByRole('button', { name: 'Add ward' }).click()
  const wardForm = page.getByRole('dialog', { name: 'Add a ward' })
  await wardForm.getByLabel('Ward name').fill('Female medical')
  await wardForm.getByLabel('Number of beds').fill('8')
  await wardForm.getByRole('button', { name: 'Add ward' }).click()
  await expect(page.getByText('8 free of 8')).toBeVisible()
  // Three beds at a time.
  const beds = page.getByRole('button', { name: /^Bed \d+ actions$/ })
  await expect(beds).toHaveCount(3)
  await page.getByRole('button', { name: 'See more (5 left)' }).click()
  await expect(beds).toHaveCount(6)
  await page.getByRole('button', { name: 'See more (2 left)' }).click()
  await expect(beds).toHaveCount(8)
  await expect(page.getByRole('button', { name: /See more/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Show less' }).click()
  await expect(beds).toHaveCount(3)
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/wards-phone.png` })

  await bottomBar(page).getByRole('button', { name: 'More' }).click()
  const more = page.getByRole('dialog', { name: 'More' })
  await expect(more.getByRole('button', { name: 'Sign out' })).toBeVisible()
  await more.getByRole('link', { name: 'Announcements' }).click()
  await expect(page).toHaveURL(/\/announcements$/)
  await page.getByRole('button', { name: 'New announcement' }).click()
  await page.getByLabel('Title').fill('New malaria protocol')
  await page.getByLabel('Message').fill('Read the new protocol before your next shift.')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByRole('button', { name: '0 of 2 read' })).toBeVisible()

  // Nurse: own bottom bar; reads the announcement; asks the admin for something;
  // reports a fault from the phone.
  const nurse = await signIn(browser, staff.NURSE)
  page = nurse.page
  for (const name of ['My patients', 'Wards', 'Handover', 'Tasks']) {
    await expect(bottomBar(page).getByText(name, { exact: true })).toBeVisible()
  }
  await page.goto('/announcements')
  await page.getByRole('button', { name: 'I have read this' }).click()
  await expect(page.getByText(/^Read /)).toBeVisible()

  await bottomBar(page).getByRole('link', { name: 'Tasks' }).click()
  await page.getByLabel('What').fill('Order more oxygen tubing')
  await page.getByRole('radio', { name: '1 hour' }).click()
  await page.getByLabel('For').selectOption({ label: 'Dr Bangura · doctor' })
  await page.getByRole('button', { name: 'Add task' }).click()
  await page.getByRole('tab', { name: 'I asked for' }).click()
  await expect(page.getByText('Order more oxygen tubing')).toBeVisible()

  await page.goto('/equipment')
  await page.getByText('Oxygen concentrator').click()
  const eq = page.getByRole('dialog', { name: 'Oxygen concentrator' })
  await eq.getByLabel('Problem').fill('Alarm keeps beeping')
  await eq.getByRole('button', { name: 'Report' }).click()
  await expect(eq.getByText('Alarm keeps beeping')).toBeVisible()

  // Admin: sees the read receipt and the fault.
  page = admin.page
  await page.goto('/announcements')
  await expect(page.getByRole('button', { name: '1 of 2 read' })).toBeVisible()
  await page.goto('/notifications')
  await expect(page.getByText('Fault reported: Oxygen concentrator')).toBeVisible()

  // Doctor: the nurse's request and the announcement arrive as notifications (count on the bell).
  const doctor = await signIn(browser, staff.DOCTOR)
  page = doctor.page
  for (const name of ['My patients', 'Results', 'Wards', 'Tasks']) {
    await expect(bottomBar(page).getByText(name, { exact: true })).toBeVisible()
  }
  await expect(page.getByRole('link', { name: 'Notifications, 2 unread' })).toBeVisible()
  await page.goto('/notifications')
  await expect(page.getByText('New task: Order more oxygen tubing')).toBeVisible()

  await doctor.context.close()
  await admin.context.close()
  await nurse.context.close()
})
