import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { validateEmail } from '../lib/format'
import type { TokenResponse, UserLogin } from '../types/api'

interface LoginErrors {
  email?: string
  password?: string
}

export default function LoginPage() {
  const { token, login, sessionMessage, clearSessionMessage } = useAuth()
  const [form, setForm] = useState<UserLogin>({ email: '', password: '' })
  const [fieldErrors, setFieldErrors] = useState<LoginErrors>({})
  const [touched, setTouched] = useState<Record<string, boolean>>({})
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(false)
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

      {serverError && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {serverError}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8"
      >
        <div>
          <label htmlFor="login-email" className="mb-1.5 block text-sm font-medium text-slate-800">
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
          />
          {fieldErrors.password && (
            <p id="login-password-error" className="mt-1.5 text-xs text-red-600">
              {fieldErrors.password}
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? 'Logging in...' : 'Log in'}
        </button>
      </form>

      <p className="text-center text-sm text-slate-600">
        New to DevFlow?{' '}
        <Link to="/signup" className="font-medium text-blue-700 hover:underline">
          Create an account
        </Link>
      </p>
    </div>
  )
}
