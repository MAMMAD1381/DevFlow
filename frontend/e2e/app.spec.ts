import { execFileSync } from 'node:child_process'
import { expect, test, type APIRequestContext } from '@playwright/test'

const MAILPIT_URL = (process.env.E2E_MAILPIT_URL || 'http://127.0.0.1:8025').replace(/\/+$/, '')

function clearAuthRateLimit(): void {
  execFileSync(
    'docker',
    [
      'compose',
      'exec',
      '-T',
      'redis',
      'sh',
      '-c',
      'keys=$(redis-cli KEYS "rl:auth:*"); if [ -n "$keys" ]; then redis-cli DEL $keys >/dev/null; fi',
    ],
    { stdio: 'ignore' },
  )
}

interface MailpitSearchResponse {
  messages?: Array<{
    ID: string
    Subject?: string
  }>
}

interface MailpitMessageResponse {
  Text?: string
  HTML?: string
}

async function getOtpFromMailpit(
  request: APIRequestContext,
  recipientEmail: string,
  subjectIncludes: string,
): Promise<string> {
  let matchedId = ''

  await expect
    .poll(
      async () => {
        const res = await request.get(
          `${MAILPIT_URL}/api/v1/search?query=${encodeURIComponent(`to:${recipientEmail}`)}`,
        )
        if (!res.ok()) return ''
        const data = (await res.json()) as MailpitSearchResponse
        const match = (data.messages ?? []).find((msg) =>
          (msg.Subject ?? '').toLowerCase().includes(subjectIncludes.toLowerCase()),
        )
        matchedId = match?.ID ?? ''
        return matchedId
      },
      { timeout: 20_000, intervals: [250, 500, 1000] },
    )
    .not.toBe('')

  const detailRes = await request.get(`${MAILPIT_URL}/api/v1/message/${matchedId}`)
  expect(detailRes.ok()).toBe(true)
  const detail = (await detailRes.json()) as MailpitMessageResponse
  const body = detail.Text || detail.HTML || ''
  const match = body.match(/\b(\d{6})\b/)
  expect(match, `Expected a 6-digit OTP in email "${subjectIncludes}"`).not.toBeNull()
  return match![1]!
}

test.describe('DevFlow end-to-end user journeys behind Nginx', () => {
  test.beforeEach(() => {
    clearAuthRateLimit()
  })

  test('signup OTP, live WebSocket notification, word CRUD, F5 reloads, review, profile update, and phone/email OTP', async ({
    page,
    request,
  }) => {
    const runId = Date.now()
    const username = `e2e_${runId}`
    const email = `e2e_${runId}@example.com`
    const updatedEmail = `e2e_new_${runId}@example.com`
    const phone = `0912${String(runId).slice(-7).padStart(7, '0')}`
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

    await expect(page.getByRole('heading', { name: 'Verify your email' })).toBeVisible()
    const signupOtp = await getOtpFromMailpit(request, email, 'Verify your DevFlow email address')
    await page.getByLabel('Verification code').fill(signupOtp)
    await page.getByRole('button', { name: 'Verify email' }).click()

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
    await expect(page.getByText('Verified', { exact: true })).toBeVisible()

    const updatedUsername = `${username}_ed`
    await page.getByLabel('Username', { exact: true }).fill(updatedUsername)
    await page.getByRole('button', { name: 'Save changes' }).click()
    await expect(page.getByText('Profile updated.')).toBeVisible()

    await page.reload()
    await expect(page).toHaveURL(/\/profile$/)
    await expect(page.getByLabel('Username', { exact: true })).toHaveValue(updatedUsername)

    // Optional phone verification via Mailpit SMS OTP
    await page.getByRole('button', { name: 'Add & verify phone' }).click()
    const phoneDialog = page.getByRole('dialog', { name: 'Verify phone number' })
    await phoneDialog.getByLabel('Mobile number').fill(phone)
    await phoneDialog.getByRole('button', { name: 'Send SMS code' }).click()
    const phoneOtp = await getOtpFromMailpit(request, email, 'Verify your DevFlow phone number')
    await phoneDialog.getByLabel('SMS verification code').fill(phoneOtp)
    await phoneDialog.getByRole('button', { name: 'Verify phone', exact: true }).click()
    await expect(page.getByText('Phone number verified.')).toBeVisible()
    await expect(page.getByText('Verified', { exact: true })).toHaveCount(2)

    // Change email verification via Mailpit OTP
    await page.getByRole('button', { name: 'Change email' }).click()
    const emailDialog = page.getByRole('dialog', { name: 'Change email address' })
    await emailDialog.getByLabel('New email').fill(updatedEmail)
    await emailDialog.getByRole('button', { name: 'Send verification code' }).click()
    const emailOtp = await getOtpFromMailpit(
      request,
      updatedEmail,
      'Confirm your new DevFlow email address',
    )
    await emailDialog.getByLabel('Verification code').fill(emailOtp)
    await emailDialog.getByRole('button', { name: 'Verify email', exact: true }).click()
    await expect(page.getByText('Email updated and verified.')).toBeVisible()
    await expect(page.getByText(updatedEmail)).toBeVisible()

    await page.getByRole('button', { name: 'Log out' }).click()
    await expect(page).toHaveURL(/\/login$/)
  })

  test('forgot and reset password via Mailpit OTP', async ({ page, request }) => {
    const runId = Date.now()
    const username = `rst_${runId}`
    const email = `rst_${runId}@example.com`
    const oldPassword = 'old-password-123'
    const newPassword = 'new-password-456'

    const signupRes = await request.post('/api/v1/auth/signup', {
      data: { username, email, password: oldPassword, phone: null },
    })
    expect(signupRes.status()).toBe(202)
    const signupOtp = await getOtpFromMailpit(request, email, 'Verify your DevFlow email address')
    const verifyRes = await request.post('/api/v1/auth/signup/verify', {
      data: { email, code: signupOtp },
    })
    expect(verifyRes.ok()).toBe(true)

    await page.goto('/login')
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: 'Forgot password?' }).click()
    await page.getByRole('button', { name: 'Send reset code' }).click()

    await expect(page.getByRole('heading', { name: 'Set a new password' })).toBeVisible()
    const resetOtp = await getOtpFromMailpit(request, email, 'Reset your DevFlow password')
    await page.getByLabel('Reset code').fill(resetOtp)
    await page.getByLabel('New password').fill(newPassword)
    await page.getByRole('button', { name: 'Reset password' }).click()

    await expect(
      page.getByText('Password reset successfully. You can now log in with your new password.'),
    ).toBeVisible()

    // Reset auth rate-limit bucket so the login checks don't collide with the 4 setup auth calls
    clearAuthRateLimit()

    // Old password rejected
    await page.getByLabel('Password').fill(oldPassword)
    await page.getByRole('button', { name: 'Log in' }).click()
    await expect(page.getByRole('alert')).toContainText(/wrong email or password/i)

    // New password succeeds
    await page.getByLabel('Password').fill(newPassword)
    await page.getByRole('button', { name: 'Log in' }).click()
    await expect(page).toHaveURL(/\/words$/)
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
