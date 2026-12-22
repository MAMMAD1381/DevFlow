export const IRANIAN_PHONE_REGEX = /^09\d{9}$/
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function formatDate(value: string | null | undefined, emptyLabel = 'Due now'): string {
  if (!value) return emptyLabel
  const timestamp = Date.parse(value)
  if (Number.isNaN(timestamp)) return emptyLabel
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(timestamp))
}

export function formatDateTime(value: string | null | undefined, emptyLabel = '-'): string {
  if (!value) return emptyLabel
  const timestamp = Date.parse(value)
  if (Number.isNaN(timestamp)) return emptyLabel
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(timestamp))
}

export function formatIntervalDays(days: number): string {
  if (days <= 0) return 'Due today'
  return days === 1 ? '1 day' : `${days} days`
}

export function validateEmail(email: string): string {
  const trimmed = email.trim()
  if (!trimmed) return 'Email is required.'
  if (trimmed.length > 255) return 'Email must be 255 characters or fewer.'
  if (!EMAIL_REGEX.test(trimmed)) return 'Enter a valid email address.'
  return ''
}

export function validateUsername(username: string): string {
  const trimmed = username.trim()
  if (!trimmed) return 'Username is required.'
  if (trimmed.length > 50) return 'Username must be 50 characters or fewer.'
  return ''
}

export function validatePassword(password: string, required = true): string {
  if (!password) {
    return required ? 'Password is required.' : ''
  }
  if (password.length < 8) return 'Password must be at least 8 characters.'
  if (password.length > 128) return 'Password must be 128 characters or fewer.'
  return ''
}

export function validatePhone(phone: string): string {
  const trimmed = phone.trim()
  if (!trimmed) return ''
  if (!IRANIAN_PHONE_REGEX.test(trimmed)) {
    return 'Phone must match Iranian mobile format: 09xxxxxxxxx.'
  }
  return ''
}

export function validateWordText(value: string, label: string, maxLength: number): string {
  const trimmed = value.trim()
  if (!trimmed) return `${label} is required.`
  if (trimmed.length > maxLength) return `${label} must be ${maxLength} characters or fewer.`
  return ''
}

export function validateExampleSentence(value: string): string {
  const trimmed = value.trim()
  if (trimmed.length > 500) return 'Example sentence must be 500 characters or fewer.'
  return ''
}

const OTP_CODE_REGEX = /^\d{6}$/

export function validateOtpCode(code: string): string {
  const trimmed = code.trim()
  if (!trimmed) return 'Verification code is required.'
  if (!OTP_CODE_REGEX.test(trimmed)) return 'Enter the 6-digit verification code.'
  return ''
}
