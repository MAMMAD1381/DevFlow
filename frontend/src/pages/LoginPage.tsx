import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import GoogleAuthButton from '../components/GoogleAuthButton'
import { useAuth } from '../context/useAuth'
import { useCountdown } from '../hooks/useCountdown'
import { apiRequest, getErrorMessage } from '../lib/api'
import { validateEmail, validateOtpCode, validatePassword } from '../lib/format'
import type {
  OtpSentResponse,
  PasswordForgotRequest,
  PasswordResetRequest,
  TokenResponse,
  UserLogin,
} from '../types/api'

interface LoginErrors {
  email?: string
  password?: string
}

interface ResetErrors {
  email?: string
  code?: string
  newPassword?: string
}

type AuthMode = 'login' | 'forgot' | 'reset'

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500'

export default function LoginPage() {
  const { token, login, sessionMessage, clearSessionMessage } = useAuth()
  const [mode, setMode] = useState<AuthMode>('login')
  const [form, setForm] = useState<UserLogin>({ email: '', password: '' })
  const [fieldErrors, setFieldErrors] = useState<LoginErrors>({})
  const [touched, setTouched] = useState<Record<string, boolean>>({})
  const [showPassword, setShowPassword] = useState(false)

  const [resetEmail, setResetEmail] = useState('')
  const [resetCode, setResetCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [showNewPassword, setShowNewPassword] = useState(false)
  const [resetErrors, setResetErrors] = useState<ResetErrors>({})

  const [infoMessage, setInfoMessage] = useState('')
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(false)
  const [resending, setResending] = useState(false)
  const resendCountdown = useCountdown(0)
  const navigate = useNavigate()

  if (token) {
    return <Navigate to="/words" replace />
  }

  const validateField = (name: keyof UserLogin, value: string): string => {
    if (name === 'email') return validateEmail(value)
    return value ? '' : 'Password is required.'
  }

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    const key = name as keyof UserLogin
    setForm((prev) => ({ ...prev, [key]: value }))
    if (touched[key]) {
      setFieldErrors((prev) => ({ ...prev, [key]: validateField(key, value) }))
    }
  }

  const handleBlur = (name: keyof UserLogin): void => {
    setTouched((prev) => ({ ...prev, [name]: true }))
    setFieldErrors((prev) => ({ ...prev, [name]: validateField(name, form[name]) }))
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const emailErr = validateEmail(form.email)
    const passwordErr = form.password ? '' : 'Password is required.'
    setTouched({ email: true, password: true })
    setFieldErrors({ email: emailErr, password: passwordErr })
    if (emailErr || passwordErr) return

    setServerError('')
    setInfoMessage('')
    clearSessionMessage()
    setLoading(true)
    try {
      const data = await apiRequest<TokenResponse>('/auth/login', {
        method: 'POST',
        json: { email: form.email.trim(), password: form.password },
      })
      login(data.access_token, data.refresh_token, data.user)
      navigate('/words')
    } catch (err) {
      setServerError(getErrorMessage(err, 'Login failed. Check your credentials and try again.'))
    } finally {
      setLoading(false)
    }
  }

  const openForgotPassword = (): void => {
    setResetEmail(form.email.trim())
    setResetCode('')
    setNewPassword('')
    setResetErrors({})
    setServerError('')
    setInfoMessage('')
    clearSessionMessage()
    setMode('forgot')
  }

  const backToLogin = (): void => {
    setMode('login')
    setResetErrors({})
    setServerError('')
    resendCountdown.reset()
  }

  const sendResetCode = async (email: string): Promise<boolean> => {
    const body: PasswordForgotRequest = { email }
    const data = await apiRequest<OtpSentResponse>('/auth/password/forgot', {
      method: 'POST',
      json: body,
    })
    setInfoMessage(data.message)
    resendCountdown.start(data.resend_after)
    return true
  }

  const handleForgotSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const emailErr = validateEmail(resetEmail)
    setResetErrors({ email: emailErr })
    if (emailErr) return

    setServerError('')
    setInfoMessage('')
    setLoading(true)
    try {
      await sendResetCode(resetEmail.trim())
      setResetCode('')
      setNewPassword('')
      setMode('reset')
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not request a password reset code.'))
    } finally {
      setLoading(false)
    }
  }

  const handleResendResetCode = async (): Promise<void> => {
    const emailErr = validateEmail(resetEmail)
    if (emailErr) {
      setResetErrors((prev) => ({ ...prev, email: emailErr }))
      return
    }
    if (resendCountdown.secondsLeft > 0 || resending) return
    setServerError('')
    setInfoMessage('')
    setResending(true)
    try {
      await sendResetCode(resetEmail.trim())
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not resend password reset code.'))
    } finally {
      setResending(false)
    }
  }

  const handleResetSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const nextErrors: ResetErrors = {
      email: validateEmail(resetEmail),
      code: validateOtpCode(resetCode),
      newPassword: validatePassword(newPassword, true),
    }
    setResetErrors(nextErrors)
    if (Object.values(nextErrors).some(Boolean)) return

    setServerError('')
    setInfoMessage('')
    setLoading(true)
    try {
      const body: PasswordResetRequest = {
        email: resetEmail.trim(),
        code: resetCode.trim(),
        new_password: newPassword,
      }
      await apiRequest('/auth/password/reset', {
        method: 'POST',
        json: body,
      })
      setForm({ email: resetEmail.trim(), password: '' })
      setResetCode('')
      setNewPassword('')
      setResetErrors({})
      resendCountdown.reset()
      setMode('login')
      setInfoMessage('Password reset successfully. You can now log in with your new password.')
    } catch (err) {
      setServerError(
        getErrorMessage(err, 'Could not reset password. Check your code and try again.'),
      )
    } finally {
      setLoading(false)
    }
  }

  if (mode === 'forgot') {
    return (
      <div className="mx-auto max-w-md space-y-6 py-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Reset your password</h1>
          <p className="text-sm text-slate-600">
            Enter your account email and we will send a 6-digit password reset code.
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

        <form
          onSubmit={handleForgotSubmit}
          noValidate
          className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8"
        >
          <div>
            <label
              htmlFor="forgot-email"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Email
            </label>
            <input
              id="forgot-email"
              name="email"
              type="email"
              autoComplete="email"
              value={resetEmail}
              onChange={(e) => {
                setResetEmail(e.target.value)
                if (resetErrors.email) setResetErrors((prev) => ({ ...prev, email: undefined }))
              }}
              aria-invalid={Boolean(resetErrors.email)}
              aria-describedby={resetErrors.email ? 'forgot-email-error' : undefined}
              className={inputClass}
            />
            {resetErrors.email && (
              <p id="forgot-email-error" className="mt-1.5 text-xs text-red-600">
                {resetErrors.email}
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Sending code...' : 'Send reset code'}
          </button>

          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <button
              type="button"
              onClick={() => {
                setServerError('')
                setResetErrors({})
                setMode('reset')
              }}
              className="font-medium text-blue-700 hover:underline"
            >
              I already have a code
            </button>
            <button
              type="button"
              onClick={() => {
                setInfoMessage('')
                backToLogin()
              }}
              className="font-medium text-slate-600 hover:text-slate-950 hover:underline"
            >
              Back to log in
            </button>
          </div>
        </form>
      </div>
    )
  }

  if (mode === 'reset') {
    return (
      <div className="mx-auto max-w-md space-y-6 py-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Set a new password</h1>
          <p className="text-sm text-slate-600">
            Enter the 6-digit code sent to your email along with your new password.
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
          onSubmit={handleResetSubmit}
          noValidate
          className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8"
        >
          <div>
            <label
              htmlFor="reset-email"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Email
            </label>
            <input
              id="reset-email"
              name="email"
              type="email"
              autoComplete="email"
              value={resetEmail}
              onChange={(e) => {
                setResetEmail(e.target.value)
                if (resetErrors.email) setResetErrors((prev) => ({ ...prev, email: undefined }))
              }}
              aria-invalid={Boolean(resetErrors.email)}
              aria-describedby={resetErrors.email ? 'reset-email-error' : undefined}
              className={inputClass}
            />
            {resetErrors.email && (
              <p id="reset-email-error" className="mt-1.5 text-xs text-red-600">
                {resetErrors.email}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="reset-code" className="mb-1.5 block text-sm font-medium text-slate-800">
              Reset code
            </label>
            <input
              id="reset-code"
              name="code"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              placeholder="123456"
              value={resetCode}
              onChange={(e) => {
                const digits = e.target.value.replace(/\D/g, '').slice(0, 6)
                setResetCode(digits)
                if (resetErrors.code) setResetErrors((prev) => ({ ...prev, code: undefined }))
              }}
              aria-invalid={Boolean(resetErrors.code)}
              aria-describedby={resetErrors.code ? 'reset-code-error' : undefined}
              className={`${inputClass} font-mono tracking-widest`}
            />
            {resetErrors.code && (
              <p id="reset-code-error" className="mt-1.5 text-xs text-red-600">
                {resetErrors.code}
              </p>
            )}
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="reset-password" className="block text-sm font-medium text-slate-800">
                New password
              </label>
              <button
                type="button"
                onClick={() => setShowNewPassword((prev) => !prev)}
                className="text-xs font-medium text-slate-600 hover:text-slate-950"
              >
                {showNewPassword ? 'Hide' : 'Show'}
              </button>
            </div>
            <input
              id="reset-password"
              name="new_password"
              type={showNewPassword ? 'text' : 'password'}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => {
                setNewPassword(e.target.value)
                if (resetErrors.newPassword) {
                  setResetErrors((prev) => ({ ...prev, newPassword: undefined }))
                }
              }}
              aria-invalid={Boolean(resetErrors.newPassword)}
              aria-describedby={
                resetErrors.newPassword ? 'reset-password-error' : 'reset-password-hint'
              }
              className={inputClass}
            />
            {resetErrors.newPassword ? (
              <p id="reset-password-error" className="mt-1.5 text-xs text-red-600">
                {resetErrors.newPassword}
              </p>
            ) : (
              <p id="reset-password-hint" className="mt-1.5 text-xs text-slate-500">
                Use at least 8 characters. Active sessions will be signed out.
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Resetting password...' : 'Reset password'}
          </button>

          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <button
              type="button"
              onClick={() => void handleResendResetCode()}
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
              onClick={() => {
                setInfoMessage('')
                backToLogin()
              }}
              className="font-medium text-slate-600 hover:text-slate-950 hover:underline"
            >
              Back to log in
            </button>
          </div>
        </form>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-md space-y-6 py-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-slate-950">Log in to DevFlow</h1>
        <p className="text-sm text-slate-600">
          Pick up your vocabulary deck and spaced-repetition reviews.
        </p>
      </div>

      {sessionMessage && (
        <div
          className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          role="status"
        >
          {sessionMessage}
        </div>
      )}

      {infoMessage && (
        <div
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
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

      <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8">
        <form onSubmit={handleSubmit} noValidate className="space-y-5">
          <div>
            <label
              htmlFor="login-email"
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              Email
            </label>
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={handleChange}
              onBlur={() => handleBlur('email')}
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? 'login-email-error' : undefined}
              className={inputClass}
            />
            {fieldErrors.email && (
              <p id="login-email-error" className="mt-1.5 text-xs text-red-600">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="login-password" className="block text-sm font-medium text-slate-800">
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
              id="login-password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              value={form.password}
              onChange={handleChange}
              onBlur={() => handleBlur('password')}
              aria-invalid={Boolean(fieldErrors.password)}
              aria-describedby={fieldErrors.password ? 'login-password-error' : undefined}
              className={inputClass}
            />
            <div className="mt-1.5 flex items-start justify-between gap-2">
              {fieldErrors.password ? (
                <p id="login-password-error" className="text-xs text-red-600">
                  {fieldErrors.password}
                </p>
              ) : (
                <span />
              )}
              <button
                type="button"
                onClick={openForgotPassword}
                className="shrink-0 text-xs font-medium text-blue-700 hover:underline"
              >
                Forgot password?
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Logging in...' : 'Log in'}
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
        New to DevFlow?{' '}
        <Link to="/signup" className="font-medium text-blue-700 hover:underline">
          Create an account
        </Link>
      </p>
    </div>
  )
}
