import { expect, test } from '@playwright/test'

test.describe('DevFlow end-to-end user journeys behind Nginx', () => {
  test('signup, live WebSocket notification, word CRUD, F5 reloads, review, and profile update', async ({
    page,
    request,
  }) => {
    const runId = Date.now()
    const username = `e2e_${runId}`
    const email = `e2e_${runId}@example.com`
    const password = 'e2e-password-123'

    let wsAuthSent = false

    page.on('websocket', (ws) => {
      if (!ws.url().includes('/ws/notifications')) return
      ws.on('framesent', (event) => {
        const text = typeof event.payload === 'string' ? event.payload : ''
        if (text.includes('"type":"auth"')) {
          wsAuthSent = true
        }
      })
    })

    await page.goto('/')
    await expect(
      page.getByRole('heading', {
        name: /Build lasting English vocabulary/i,
      }),
    ).toBeVisible()

    await page.getByRole('link', { name: 'Create account' }).click()
    await expect(page).toHaveURL(/\/signup$/)

    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Create account' }).click()

    await expect(page).toHaveURL(/\/words$/)
    await expect(page.getByText('Your vocabulary list is empty.')).toBeVisible()

    await expect.poll(() => wsAuthSent, { timeout: 10_000 }).toBe(true)

    const bell = page.getByRole('button', { name: 'Notifications' })
    const initialBadge = await bell.locator('span').count()
    if (initialBadge === 0) {
      const loginRes = await request.post('/api/v1/auth/login', {
        data: { email, password },
      })
      expect(loginRes.ok()).toBe(true)
    }

    await expect(bell.locator('span')).toBeVisible({ timeout: 20_000 })
    await bell.click()
    await expect(page.getByRole('region', { name: 'Notifications list' })).toBeVisible()
    await expect(page.getByText('No new notifications.')).toHaveCount(0)

    await page.getByRole('button', { name: 'Clear all' }).click()
    await expect(page.getByText('No new notifications.')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(bell).toHaveAttribute('aria-expanded', 'false')

    await page.getByRole('button', { name: 'Add word' }).click()
    await page.getByLabel('Word', { exact: true }).fill('concise')
    await page.getByLabel('Meaning', { exact: true }).fill('giving information clearly and briefly')
    await page.getByRole('button', { name: 'Save word' }).click()
    await expect(page.getByText('Added "concise" to your vocabulary.')).toBeVisible()

    await page.getByLabel('Word', { exact: true }).fill('lucid')
    await page
      .getByLabel('Meaning', { exact: true })
      .fill('expressed clearly and easy to understand')
    await page
      .getByLabel('Example sentence (optional)', { exact: true })
      .fill('Her explanation was lucid.')
    await page.getByRole('button', { name: 'Save word' }).click()
    await expect(page.getByText('Added "lucid" to your vocabulary.')).toBeVisible()

    // Reload /words directly via Nginx SPA fallback
    await page.reload()
    await expect(page).toHaveURL(/\/words$/)
    await expect(page.getByRole('cell', { name: 'concise', exact: true })).toBeVisible()
    await expect(page.getByRole('cell', { name: 'lucid', exact: true })).toBeVisible()
    await expect(page.getByRole('cell', { name: 'None', exact: true })).toBeVisible()

    // Edit word flow
    await page.locator('tr', { hasText: 'concise' }).getByRole('link', { name: 'Edit' }).click()
    await expect(page).toHaveURL(/\/words\/\d+\/edit$/)
    await page.getByLabel('Meaning', { exact: true }).fill('brief and clear')
    await page.getByRole('button', { name: 'Save changes' }).click()
    await expect(page.getByText('Changes saved.')).toBeVisible()

    // Review flow
    await page.getByRole('link', { name: 'Review', exact: true }).click()
    await expect(page).toHaveURL(/\/review$/)
    await expect(page.getByRole('button', { name: 'Show answer' })).toBeVisible()
    await page.getByRole('button', { name: 'Show answer' }).click()
    await page.getByRole('button', { name: /Good/i }).click()
    await expect(page.getByRole('status')).toContainText('scheduled for')

    // Profile update + F5 reload
    await page.getByRole('link', { name: 'Profile' }).click()
    await expect(page).toHaveURL(/\/profile$/)
    const updatedUsername = `${username}_ed`
    await page.getByLabel('Username', { exact: true }).fill(updatedUsername)
    await page.getByRole('button', { name: 'Save changes' }).click()
    await expect(page.getByText('Profile updated.')).toBeVisible()

    await page.reload()
    await expect(page).toHaveURL(/\/profile$/)
    await expect(page.getByLabel('Username', { exact: true })).toHaveValue(updatedUsername)

    await page.getByRole('button', { name: 'Log out' }).click()
    await expect(page).toHaveURL(/\/login$/)
  })

  test('admin login and direct F5 reload on /admin', async ({ page }) => {
    const adminEmail = process.env.E2E_ADMIN_EMAIL
    const adminPassword = process.env.E2E_ADMIN_PASSWORD
    test.skip(!adminEmail || !adminPassword, 'E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD not set')

    await page.goto('/login')
    await page.getByLabel('Email').fill(adminEmail ?? '')
    await page.getByLabel('Password').fill(adminPassword ?? '')
    await page.getByRole('button', { name: 'Log in' }).click()

    await expect(page).toHaveURL(/\/words$/)
    await page.getByRole('link', { name: 'Admin' }).click()
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByRole('heading', { name: 'User Directory' })).toBeVisible()
    await expect(page.getByRole('cell', { name: adminEmail ?? '' })).toBeVisible()

    // Reload /admin directly via Nginx SPA fallback
    await page.reload()
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByRole('heading', { name: 'User Directory' })).toBeVisible()
    await expect(page.getByRole('cell', { name: adminEmail ?? '' })).toBeVisible()
  })
})
