import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import type { UserResponse, UserUpdate } from '../types/api'

interface ProfileFormState {
  username: string
  phone: string
  password: string
}

export default function ProfilePage() {
  const { token, logout, updateUser } = useAuth()
  const navigate = useNavigate()
  const [user, setUser] = useState<UserResponse | null>(null)
  const [profileForm, setProfileForm] = useState<ProfileFormState>({
    username: '',
    phone: '',
    password: '',
  })
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadProfile = useCallback(async (): Promise<void> => {
    try {
      const data = await apiRequest<UserResponse>('/users/me')
      setUser(data)
      updateUser(data)
      setProfileForm({ username: data.username, phone: data.phone ?? '', password: '' })
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load profile'))
    }
  }, [updateUser])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadProfile()
  }, [token, navigate, loadProfile])

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    setProfileForm((prev) => ({ ...prev, [name]: value }))
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    setError('')
    setSuccess('')
    const changedPassword = profileForm.password.trim() !== ''
    try {
      const body: UserUpdate = {
        username: profileForm.username || undefined,
        phone: profileForm.phone || null,
        password: changedPassword ? profileForm.password : undefined,
      }
      const updated = await apiRequest<UserResponse>('/users/me', {
        method: 'PATCH',
        json: body,
      })

      if (changedPassword) {
        logout('Password updated. Please log in with your new password.')
        navigate('/login', { replace: true })
        return
      }

      setUser(updated)
      updateUser(updated)
      setProfileForm({ username: updated.username, phone: updated.phone ?? '', password: '' })
      setSuccess('Profile updated.')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to update profile'))
    }
  }

  const handleDeleteAccount = async (): Promise<void> => {
    if (!confirm('Delete your account? This cannot be undone.')) return
    setError('')
    try {
      await apiRequest('/users/me', { method: 'DELETE' })
      logout()
      navigate('/')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to delete account'))
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-slate-900">Profile</h2>

      {user && (
        <div className="space-y-1 rounded-xl border border-slate-200 bg-white p-5 text-sm shadow-sm">
          <p>
            <strong>Username:</strong> {user.username}
          </p>
          <p>
            <strong>Email:</strong> {user.email}
          </p>
          <p>
            <strong>Phone:</strong> {user.phone ?? '-'}
          </p>
        </div>
      )}

      {success && (
        <div className="rounded-lg bg-emerald-100 p-3 text-sm text-emerald-800" role="status">
          {success}
        </div>
      )}

      {error && (
        <div className="rounded-lg bg-red-100 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-lg font-semibold text-slate-900">Edit Profile</h3>
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div>
            <label
              htmlFor="profile-username"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Username
            </label>
            <input
              id="profile-username"
              name="username"
              value={profileForm.username}
              onChange={handleChange}
              required
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="profile-phone"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Phone
            </label>
            <input
              id="profile-phone"
              name="phone"
              value={profileForm.phone}
              onChange={handleChange}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="profile-password"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              New Password (optional)
            </label>
            <input
              id="profile-password"
              name="password"
              value={profileForm.password}
              onChange={handleChange}
              type="password"
              placeholder="leave blank to keep current"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Save Changes
          </button>
        </form>
      </div>

      <button
        type="button"
        onClick={() => void handleDeleteAccount()}
        className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
      >
        Delete Account
      </button>
    </div>
  )
}
