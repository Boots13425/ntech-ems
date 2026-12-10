import { expect, test } from '@playwright/test'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

test('template files and inline images persist into campaign and follow-up review', async ({ page, context }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/login')
  await page.getByLabel('Email address', { exact: true }).fill(process.env.E2E_EMAIL!)
  await page.getByLabel('Password', { exact: true }).fill(process.env.E2E_PASSWORD!)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByRole('button', { name: 'Set up authenticator' }).click()
  const secret = await page.locator('code').textContent()
  const python = fileURLToPath(new URL('../../backend/.venv/Scripts/python.exe', import.meta.url))
  const result = spawnSync(python, ['-c', 'import sys,pyotp;print(pyotp.TOTP(sys.stdin.read().strip()).now())'], { input: secret || '', encoding: 'utf8' })
  expect(result.status).toBe(0)
  await page.getByLabel('Authentication or recovery code').fill(result.stdout.trim())
  await page.getByRole('button', { name: 'Verify and continue' }).click()
  await expect(page.getByRole('heading', { name: 'Save your recovery codes' })).toBeVisible()
  await page.getByRole('button', { name: 'I’ve saved my codes' }).click()
  await expect(page.getByRole('heading', { name: /Hello,/ })).toBeVisible()

  const csrf = (await context.cookies()).find(c => c.name === 'ntech_csrf')!.value
  const headers = { 'X-CSRF-Token': csrf, Origin: process.env.E2E_BASE_URL! }
  const org = await page.request.post('/api/organizations', { headers, data: { name: 'Attachment Organization', country: 'Cameroon', classifications: ['prospect'] } })
  expect(org.ok()).toBeTruthy()
  const orgId = (await org.json()).id
  expect((await page.request.post(`/api/organizations/${orgId}/contacts`, { headers, data: { full_name: 'Attachment Contact', email: 'attachments@example.org', is_primary: true } })).ok()).toBeTruthy()
  await page.getByRole('link', { name: 'Email campaigns', exact: true }).click()
  await page.getByRole('link', { name: 'Templates', exact: true }).click()
  await page.getByLabel('Name', { exact: true }).fill('Files template')
  await page.getByLabel('Subject', { exact: true }).fill('Hello {{company_name}}')
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill('Hello {{contact_name}}\nhttps://example.org/brochure')
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aPioAAAAASUVORK5CYII=', 'base64')
  await page.getByLabel('Attach files', { exact: true }).setInputFiles([
    { name: 'photo.png', mimeType: 'image/png', buffer: png },
    { name: 'brochure.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7 test') },
  ])
  await expect(page.getByRole('button', { name: 'Remove brochure.pdf' })).toBeEnabled()
  await page.getByRole('checkbox', { name: 'Show photo.png inside email' }).check()
  await expect(page.getByAltText('photo.png')).toBeVisible()
  await page.getByRole('button', { name: 'Save template', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Files template' })).toBeVisible()
  await page.getByRole('link', { name: 'Campaigns', exact: true }).click()
  await page.getByRole('link', { name: 'Create campaign', exact: true }).click()
  await page.getByLabel('Campaign name', { exact: true }).fill('Files campaign')
  await page.getByRole('checkbox', { name: 'Attachment Organization', exact: true }).check()
  await page.getByLabel('Use template').selectOption({ label: 'Files template' })
  await expect(page.getByAltText('photo.png')).toBeVisible()
  await page.getByRole('checkbox', { name: 'Enable follow-ups when no response is received' }).check()
  await page.getByLabel('Subject', { exact: true }).nth(1).fill('Following up')
  await page.getByRole('textbox', { name: 'Message', exact: true }).nth(1).fill('Please see the notes')
  await page.getByLabel('Attach files', { exact: true }).nth(1).setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('Follow-up notes') })
  await expect(page.getByRole('button', { name: 'Remove notes.txt' })).toBeEnabled()
  await page.getByRole('button', { name: 'Submit for approval', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Files campaign', exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByAltText('photo.png')).toBeVisible()
  await expect(page.getByRole('link', { name: 'brochure.pdf', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'notes.txt', exact: true })).toBeVisible()
  const href = await page.getByRole('link', { name: 'notes.txt', exact: true }).getAttribute('href')
  expect(await (await page.request.get(href!)).text()).toBe('Follow-up notes')
  await page.getByRole('button', { name: 'Approve', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Launch campaign', exact: true })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: '../.verification/attachments-mobile.png', fullPage: true })
  expect(errors).toEqual([])
})
