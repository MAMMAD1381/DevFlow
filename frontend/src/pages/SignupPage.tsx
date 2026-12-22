import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import GoogleAuthButton from '../components/GoogleAuthButton'
import { useAuth } from '../context/useAuth'
import { useCountdown } from '../hooks/useCountdown'
import { apiRequest, getErrorMessage } from '../lib/api'
import {
  validateEmail,
  validateOtpCode,
  validatePassword,
  validatePhone,
  validateUsername,
} from '../lib/format'
import type {
  SignupPendingResponse,
  SignupResendRequest,
  SignupVerifyRequest,
  TokenResponse,
  UserCreate,
} from '../types/api'

interface SignupFormState {
  username: string
  email: string
  password: string
  phone: string
}

type SignupErrors = Partial<Record<keyof SignupFormState, string>>
type SignupStep = 'details' | 'verify'

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500'

export default function SignupPage() {
  const { token, login, clearSessionMessage } = useAuth()
  const [step, setStep] = useState<SignupStep>('details')
  const [form, setForm] = useState<SignupFormState>({
    username: '',
    email: '',
    password: '',
    phone: '',
  })
  const [fieldErrors, setFieldErrors] = useState<SignupErrors>({})
  const [touched, setTouched] = useState<Record<string, boolean>>({})
  const [showPassword, setShowPassword] = useState(false)
  const [pendingEmail, setPendingEmail] = useState('')
  const [otpCode, setOtpCode] = useState('')
  const [otpError, setOtpError] = useState('')
  const [infoMessage, setInfoMessage] = useState('')
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(false)
  const [resending, setResending] = useState(false)
  const resendCountdown = useCountdown(0)
  const navigate = useNavigate()

  if (token) {
    return <Navigate to="/words" replace />
  }

  const validateField = (name: keyof SignupFormState, value: string): string => {
    switch (name) {
      case 'username':
        return validateUsername(value)
      case 'email':
        return validateEmail(value)
      case 'password':
        return validatePassword(value, true)
      case 'phone':
        return validatePhone(value)
    }
  }

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    const key = name as keyof SignupFormState
    setForm((prev) => ({ ...prev, [key]: value }))
    if (touched[key]) {
      setFieldErrors((prev) => ({ ...prev, [key]: validateField(key, value) }))
    }
  }

  const handleBlur = (name: keyof SignupFormState): void => {
    setTouched((prev) => ({ ...prev, [name]: true }))
    setFieldErrors((prev) => ({ ...prev, [name]: validateField(name, form[name]) }))
  }

  const handleSubmitDetails = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const nextErrors: SignupErrors = {
      username: validateUsername(form.username),
      email: validateEmail(form.email),
      password: validatePassword(form.password, true),
      phone: validatePhone(form.phone),
    }
    setTouched({ username: true, email: true, password: true, phone: true })
    setFieldErrors(nextErrors)
    if (Object.values(nextErrors).some(Boolean)) return

    setServerError('')
    setInfoMessage('')
    clearSessionMessage()
    setLoading(true)
    try {
      const trimmedPhone = form.phone.trim()
      const body: UserCreate = {
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: trimmedPhone || null,
      }
      const data = await apiRequest<SignupPendingResponse>('/auth/signup', {
        method: 'POST',
        json: body,
      })
      setPendingEmail(data.email)
      setOtpCode('')
      setOtpError('')
      setInfoMessage(data.message || `We sent a 6-digit verification code to ${data.email}.`)
      resendCountdown.start(data.resend_after)
      setStep('verify')
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not create account. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  const handleVerifyOtp = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const err = validateOtpCode(otpCode)
    setOtpError(err)
    if (err) return

    setServerError('')
    setInfoMessage('')
    clearSessionMessage()
    setLoading(true)
    try {
      const body: SignupVerifyRequest = {
        email: pendingEmail,
        code: otpCode.trim(),
      }
      const data = await apiRequest<TokenResponse>('/auth/signup/verify', {
        method: 'POST',
        json: body,
      })
      login(data.access_token, data.refresh_token, data.user)
      navigate('/words')
    } catch (error) {
      setServerError(
        getErrorMessage(error, 'Invalid or expired verification code. Please try again.'),
      )
    } finally {
      setLoading(false)
    }
  }

  const handleResendOtp = async (): Promise<void> => {
    if (!pendingEmail || resendCountdown.secondsLeft > 0 || resending) return
    setServerError('')
    setInfoMessage('')
    setResending(true)
    try {
      const body: SignupResendRequest = { email: pendingEmail }
      const data = await apiRequest<SignupPendingResponse>('/auth/signup/resend', {
        method: 'POST',
        json: body,
      })
      setInfoMessage(data.message || `A new verification code was sent to ${pendingEmail}.`)
      resendCountdown.start(data.resend_after)
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not resend verification code.'))
    } finally {
      setResending(false)
    }
  }

  const handleBackToDetails = (): void => {
    setStep('details')
    setOtpCode('')
    setOtpError('')
    setServerError('')
    setInfoMessage('')
    resendCountdown.reset()
  }

  if (step === 'verify') {
    return (
      <div className="mx-auto max-w-md space-y-6 py-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Verify your email</h1>
          <p className="text-sm text-slate-600">
            Enter the 6-digit code sent to{' '}
            <span className="font-medium text-slate-900">{pendingEmail}</span> to finish creating
            your account.
          </p>
        </div>

        {infoMessage && (
          <div
            className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900"
            role="status"
          >
            {infoMessage}
          </div>
        )}

        {serverError && (
          <div
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
            role="alert"
          >
            {serverError}
          </div>
        )}

        <form
          onSubmit={handleVerifyOtp}
          noValidate
          className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8"
        >
          <div>
            <label htmlFor="signup-otp" className="mb-1.5 block text-sm font-medium text-slate-800">
              Verification code
            </label>
            <input
              id="signup-otp"
              name="code"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              placeholder="123456"
              value={otpCode}
              onChange={(e) => {
                const digits = e.target.value.replace(/\D/g, '').slice(0, 6)
                setOtpCode(digits)
                if (otpError) setOtpError('')
              }}
              aria-invalid={Boolean(otpError)}
              aria-describedby={otpError ? 'signup-otp-error' : 'signup-otp-hint'}
              className={`${inputClass} font-mono tracking-widest`}
            />
            {otpError ? (
              <p id="signup-otp-error" className="mt-1.5 text-xs text-red-600">
                {otpError}
              </p>
            ) : (
              <p id="signup-otp-hint" className="mt-1.5 text-xs text-slate-500">
                Check your inbox (and spam folder) for the 6-digit code.
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Verifying...' : 'Verify email'}
          </button>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-sm">
            <button
              type="button"
              onClick={() => void handleResendOtp()}
              disabled={resendCountdown.secondsLeft > 0 || resending}
              className="font-medium text-blue-700 hover:underline disabled:cursor-not-allowed disabled:text-slate-400 disabled:no-underline"
            >
              {resending
                ? 'Sending...'
                : resendCountdown.secondsLeft > 0
                  ? `Resend code in ${resendCountdown.secondsLeft}s`
                  : 'Resend code'}
            </button>
            <button
              type="button"
              onClick={handleBackToDetails}
              className="font-medium text-slate-600 hover:text-slate-950 hover:underline"
            >
              Use a different email
            </button>
          </div>
        </form>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-md space-y-6 py-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-slate-950">Create your account</h1>
        <p className="text-sm text-slate-600">
          Start building your personal spaced-repetition vocabulary deck.
        </p>
      </div>

      {serverError && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {serverError}
        </div>
      )}

      <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8">
        <form onSubmit={handleSubmitDetails} noValidate className="space-y-5">
          <div>
            <label
              htmlFor="signup-username"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Username
            </label>
            <input
              id="signup-username"
              name="username"
              autoComplete="username"
              value={form.username}
              onChange={handleChange}
              onBlur={() => handleBlur('username')}
              placeholder="e.g. ali"
              aria-invalid={Boolean(fieldErrors.username)}
              aria-describedby={fieldErrors.username ? 'signup-username-error' : undefined}
              className={inputClass}
            />
            {fieldErrors.username && (
              <p id="signup-username-error" className="mt-1.5 text-xs text-red-600">
                {fieldErrors.username}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="signup-email"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Email
            </label>
            <input
              id="signup-email"
              name="email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={handleChange}
              onBlur={() => handleBlur('email')}
              placeholder="you@example.com"
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? 'signup-email-error' : undefined}
              className={inputClass}
            />
            {fieldErrors.email && (
              <p id="signup-email-error" className="mt-1.5 text-xs text-red-600">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="signup-password" className="block text-sm font-medium text-slate-800">
                Password
              </label>
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="text-xs font-medium text-slate-600 hover:text-slate-950"
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
            <input
              id="signup-password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="new-password"
              value={form.password}
              onChange={handleChange}
              onBlur={() => handleBlur('password')}
              aria-invalid={Boolean(fieldErrors.password)}
              aria-describedby={
                fieldErrors.password ? 'signup-password-error' : 'signup-password-hint'
              }
              className={inputClass}
            />
            {fieldErrors.password ? (
              <p id="signup-password-error" className="mt-1.5 text-xs text-red-600">
                {fieldErrors.password}
              </p>
            ) : (
              <p id="signup-password-hint" className="mt-1.5 text-xs text-slate-500">
                Use at least 8 characters.
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="signup-phone"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Phone (optional)
            </label>
            <input
              id="signup-phone"
              name="phone"
              type="tel"
              autoComplete="tel"
              value={form.phone}
              onChange={handleChange}
              onBlur={() => handleBlur('phone')}
              placeholder="09123456789"
              aria-invalid={Boolean(fieldErrors.phone)}
              aria-describedby={fieldErrors.phone ? 'signup-phone-error' : 'signup-phone-hint'}
              className={inputClass}
            />
            {fieldErrors.phone ? (
              <p id="signup-phone-error" className="mt-1.5 text-xs text-red-600">
                {fieldErrors.phone}
              </p>
            ) : (
              <p id="signup-phone-hint" className="mt-1.5 text-xs text-slate-500">
                Optional mobile number in 09xxxxxxxxx format.
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Sending code...' : 'Create account'}
          </button>
        </form>

        <div className="relative flex items-center py-1">
          <div className="grow border-t border-slate-200" />
          <span className="mx-3 shrink text-xs text-slate-500">or</span>
          <div className="grow border-t border-slate-200" />
        </div>

        <GoogleAuthButton />
      </div>

      <p className="text-center text-sm text-slate-600">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-blue-700 hover:underline">
          Log in
        </Link>
      </p>
    </div>
  )
}
