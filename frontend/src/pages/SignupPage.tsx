import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import type { TokenResponse, UserCreate } from '../types/api'

interface SignupFormState {
  username: string
  email: string
  password: string
  phone: string
}

export default function SignupPage() {
  const [form, setForm] = useState<SignupFormState>({
    username: '',
    email: '',
    password: '',
    phone: '',
  })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const { login, clearSessionMessage } = useAuth()

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    setForm((prev) => ({ ...prev, [name]: value }))
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    setError('')
    clearSessionMessage()
    setLoading(true)
    try {
      const body: UserCreate = {
        username: form.username,
        email: form.email,
        password: form.password,
        phone: form.phone || null,
      }
      const data = await apiRequest<TokenResponse>('/auth/signup', {
        method: 'POST',
        json: body,
      })
      login(data.access_token, data.refresh_token, data.user)
      navigate('/words')
    } catch (err) {
      setError(getErrorMessage(err, 'Signup failed'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold text-slate-900">Create Account</h2>
      {error && (
        <div className="rounded-lg bg-red-100 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div>
          <label
            htmlFor="signup-username"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Username
          </label>
          <input
            id="signup-username"
            name="username"
            value={form.username}
            onChange={handleChange}
            required
            placeholder="e.g. ali"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="signup-email" className="mb-1 block text-sm font-medium text-slate-700">
            Email
          </label>
          <input
            id="signup-email"
            name="email"
            value={form.email}
            onChange={handleChange}
            required
            type="email"
            placeholder="e.g. ali@example.com"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label
            htmlFor="signup-password"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Password
          </label>
          <input
            id="signup-password"
            name="password"
            value={form.password}
            onChange={handleChange}
            required
            type="password"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="signup-phone" className="mb-1 block text-sm font-medium text-slate-700">
            Phone (optional)
          </label>
          <input
            id="signup-phone"
            name="phone"
            value={form.phone}
            onChange={handleChange}
            placeholder="e.g. 09123456789"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? 'Signing up...' : 'Sign up'}
        </button>
      </form>
      <p className="text-sm text-slate-600">
        Already have an account?{' '}
        <Link to="/login" className="text-blue-600 hover:underline">
          Log in
        </Link>
      </p>
    </div>
  )
}
