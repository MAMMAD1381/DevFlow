import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { validateEmail, validatePassword, validatePhone, validateUsername } from '../lib/format'
import type { TokenResponse, UserCreate } from '../types/api'

interface SignupFormState {
  username: string
  email: string
  password: string
  phone: string
}

type SignupErrors = Partial<Record<keyof SignupFormState, string>>

export default function SignupPage() {
  const { token, login, clearSessionMessage } = useAuth()
  const [form, setForm] = useState<SignupFormState>({
    username: '',
    email: '',
    password: '',
    phone: '',
  })
  const [fieldErrors, setFieldErrors] = useState<SignupErrors>({})
  const [touched, setTouched] = useState<Record<string, boolean>>({})
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(false)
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

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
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
      const data = await apiRequest<TokenResponse>('/auth/signup', {
        method: 'POST',
        json: body,
      })
      login(data.access_token, data.refresh_token, data.user)
      navigate('/words')
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not create account. Please try again.'))
    } finally {
      setLoading(false)
    }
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

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 sm:p-8"
      >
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
          />
          {fieldErrors.username && (
            <p id="signup-username-error" className="mt-1.5 text-xs text-red-600">
              {fieldErrors.username}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="signup-email" className="mb-1.5 block text-sm font-medium text-slate-800">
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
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
          <label htmlFor="signup-phone" className="mb-1.5 block text-sm font-medium text-slate-800">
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
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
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
          {loading ? 'Creating account...' : 'Create account'}
        </button>
      </form>

      <p className="text-center text-sm text-slate-600">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-blue-700 hover:underline">
          Log in
        </Link>
      </p>
    </div>
  )
}
