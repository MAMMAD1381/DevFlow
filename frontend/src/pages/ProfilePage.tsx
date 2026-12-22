import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import ChangeEmailModal from '../components/ChangeEmailModal'
import VerificationBadge from '../components/VerificationBadge'
import VerifyPhoneModal from '../components/VerifyPhoneModal'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { formatDate, validatePassword, validatePhone, validateUsername } from '../lib/format'
import type { UserResponse, UserUpdate } from '../types/api'

interface ProfileFormState {
  username: string
  phone: string
  password: string
}

type ProfileErrors = Partial<Record<keyof ProfileFormState, string>>

export default function ProfilePage() {
  const { token, logout, updateUser } = useAuth()
  const navigate = useNavigate()
  const [user, setUser] = useState<UserResponse | null>(null)
  const [profileForm, setProfileForm] = useState<ProfileFormState>({
    username: '',
    phone: '',
    password: '',
  })
  const [fieldErrors, setFieldErrors] = useState<ProfileErrors>({})
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [emailModalOpen, setEmailModalOpen] = useState(false)
  const [phoneModalOpen, setPhoneModalOpen] = useState(false)
  const [confirmingDelete, setConfirmingDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const loadProfile = useCallback(async (): Promise<void> => {
    setLoading(true)
    setError('')
    try {
      const data = await apiRequest<UserResponse>('/users/me')
      setUser(data)
      updateUser(data)
      setProfileForm({ username: data.username, phone: data.phone ?? '', password: '' })
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load profile.'))
    } finally {
      setLoading(false)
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
    const key = name as keyof ProfileFormState
    setProfileForm((prev) => ({ ...prev, [key]: value }))
    if (fieldErrors[key]) {
      setFieldErrors((prev) => ({ ...prev, [key]: undefined }))
    }
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const nextErrors: ProfileErrors = {
      username: validateUsername(profileForm.username),
      phone: validatePhone(profileForm.phone),
      password: validatePassword(profileForm.password, false),
    }
    setFieldErrors(nextErrors)
    if (Object.values(nextErrors).some(Boolean)) return

    setError('')
    setSuccess('')
    setSaving(true)
    const changedPassword = profileForm.password.trim() !== ''
    const hadPassword = user?.has_password !== false
    try {
      const trimmedPhone = profileForm.phone.trim()
      const body: UserUpdate = {
        username: profileForm.username.trim(),
        phone: trimmedPhone || null,
        password: changedPassword ? profileForm.password : undefined,
      }
      const updated = await apiRequest<UserResponse>('/users/me', {
        method: 'PATCH',
        json: body,
      })

      if (changedPassword) {
        logout(
          hadPassword
            ? 'Password updated. Please log in with your new password.'
            : 'Password set. You can now log in with email and password.',
        )
        navigate('/login', { replace: true })
        return
      }

      setUser(updated)
      updateUser(updated)
      setProfileForm({ username: updated.username, phone: updated.phone ?? '', password: '' })
      setSuccess('Profile updated.')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to update profile.'))
    } finally {
      setSaving(false)
    }
  }

  const handleEmailVerified = (updated: UserResponse): void => {
    setEmailModalOpen(false)
    setUser(updated)
    updateUser(updated)
    setError('')
    setSuccess('Email updated and verified.')
  }

  const handlePhoneVerified = (updated: UserResponse): void => {
    setPhoneModalOpen(false)
    setUser(updated)
    updateUser(updated)
    setProfileForm((prev) => ({ ...prev, phone: updated.phone ?? '' }))
    setError('')
    setSuccess('Phone number verified.')
  }

  const handleDeleteAccount = async (): Promise<void> => {
    setDeleting(true)
    setError('')
    try {
      await apiRequest('/users/me', { method: 'DELETE' })
      logout()
      navigate('/')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to delete account.'))
      setDeleting(false)
    }
  }

  const isPasswordless = user?.has_password === false

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-slate-950">Profile</h1>
        <p className="text-sm text-slate-600">
          Manage your display name, verified email, optional mobile number, and password.
        </p>
      </div>

      {success && (
        <div
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          role="status"
        >
          {success}
        </div>
      )}

      {error && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
          <div className="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
          <div className="h-4 w-1/2 animate-pulse rounded bg-slate-100" />
          <div className="h-4 w-1/4 animate-pulse rounded bg-slate-100" />
        </div>
      ) : (
        <>
          {user && (
            <dl className="grid gap-4 rounded-xl border border-slate-200 bg-white p-6 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs font-medium text-slate-500">Username</dt>
                <dd className="mt-1 font-medium text-slate-950">{user.username}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Email</dt>
                <dd className="mt-1 flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-950">{user.email}</span>
                  <VerificationBadge verified={Boolean(user.email_verified)} />
                </dd>
                <button
                  type="button"
                  onClick={() => setEmailModalOpen(true)}
                  className="mt-1.5 text-xs font-medium text-blue-700 hover:underline"
                >
                  Change email
                </button>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Phone</dt>
                <dd className="mt-1 flex flex-wrap items-center gap-2">
                  <span className="font-mono text-slate-900 tabular-nums">
                    {user.phone ?? 'Not set'}
                  </span>
                  {user.phone && <VerificationBadge verified={Boolean(user.phone_verified)} />}
                </dd>
                {(!user.phone || !user.phone_verified) && (
                  <button
                    type="button"
                    onClick={() => setPhoneModalOpen(true)}
                    className="mt-1.5 text-xs font-medium text-blue-700 hover:underline"
                  >
                    {user.phone ? 'Verify phone' : 'Add & verify phone'}
                  </button>
                )}
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Member since</dt>
                <dd className="mt-1 font-mono text-slate-900 tabular-nums">
                  {formatDate(user.created_at, '-')}
                </dd>
              </div>
            </dl>
          )}

          <section aria-label="Edit profile" className="space-y-4">
            <h2 className="text-lg font-semibold text-slate-950">Account details</h2>
            <form
              onSubmit={handleSubmit}
              noValidate
              className="space-y-5 rounded-xl border border-slate-200 bg-white p-6"
            >
              <div>
                <label
                  htmlFor="profile-username"
                  className="mb-1.5 block text-sm font-medium text-slate-800"
                >
                  Username
                </label>
                <input
                  id="profile-username"
                  name="username"
                  value={profileForm.username}
                  onChange={handleChange}
                  aria-invalid={Boolean(fieldErrors.username)}
                  aria-describedby={fieldErrors.username ? 'profile-username-error' : undefined}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {fieldErrors.username && (
                  <p id="profile-username-error" className="mt-1 text-xs text-red-600">
                    {fieldErrors.username}
                  </p>
                )}
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label
                    htmlFor="profile-phone"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Phone (optional)
                  </label>
                  {profileForm.phone && (
                    <button
                      type="button"
                      onClick={() => {
                        setProfileForm((prev) => ({ ...prev, phone: '' }))
                        setFieldErrors((prev) => ({ ...prev, phone: undefined }))
                      }}
                      className="text-xs font-medium text-slate-600 hover:text-slate-950 hover:underline"
                    >
                      Clear phone
                    </button>
                  )}
                </div>
                <input
                  id="profile-phone"
                  name="phone"
                  type="tel"
                  value={profileForm.phone}
                  onChange={handleChange}
                  placeholder="09123456789"
                  aria-invalid={Boolean(fieldErrors.phone)}
                  aria-describedby={
                    fieldErrors.phone ? 'profile-phone-error' : 'profile-phone-hint'
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {fieldErrors.phone ? (
                  <p id="profile-phone-error" className="mt-1 text-xs text-red-600">
                    {fieldErrors.phone}
                  </p>
                ) : (
                  <p id="profile-phone-hint" className="mt-1 text-xs text-slate-500">
                    Optional mobile number (09xxxxxxxxx). Changing it clears verification until you
                    confirm via SMS.
                  </p>
                )}
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label
                    htmlFor="profile-password"
                    className="block text-sm font-medium text-slate-800"
                  >
                    {isPasswordless ? 'Set password (optional)' : 'New password (optional)'}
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
                  id="profile-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  value={profileForm.password}
                  onChange={handleChange}
                  placeholder={
                    isPasswordless
                      ? 'Create a password to also sign in with email'
                      : 'Leave blank to keep current password'
                  }
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={
                    fieldErrors.password ? 'profile-password-error' : 'profile-password-hint'
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {fieldErrors.password ? (
                  <p id="profile-password-error" className="mt-1 text-xs text-red-600">
                    {fieldErrors.password}
                  </p>
                ) : (
                  <p id="profile-password-hint" className="mt-1 text-xs text-slate-500">
                    {isPasswordless
                      ? 'You currently sign in with Google. Setting a password lets you log in with email too, and signs you out across sessions.'
                      : 'Changing your password signs you out across sessions for security.'}
                  </p>
                )}
              </div>

              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {saving ? 'Saving...' : 'Save changes'}
              </button>
            </form>
          </section>

          <section
            aria-label="Delete account"
            className="space-y-3 rounded-xl border border-red-200 bg-white p-6"
          >
            <h2 className="text-base font-semibold text-red-700">Danger zone</h2>
            <p className="text-sm text-slate-600">
              Deleting your account permanently removes your profile, vocabulary words, and review
              history.
            </p>
            {!confirmingDelete ? (
              <button
                type="button"
                onClick={() => setConfirmingDelete(true)}
                className="rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50"
              >
                Delete account
              </button>
            ) : (
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => void handleDeleteAccount()}
                  className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60"
                >
                  {deleting ? 'Deleting...' : 'Confirm account deletion'}
                </button>
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => setConfirmingDelete(false)}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                >
                  Cancel
                </button>
              </div>
            )}
          </section>
        </>
      )}

      {emailModalOpen && user && (
        <ChangeEmailModal
          currentEmail={user.email}
          onClose={() => setEmailModalOpen(false)}
          onVerified={handleEmailVerified}
        />
      )}

      {phoneModalOpen && user && (
        <VerifyPhoneModal
          initialPhone={user.phone ?? ''}
          onClose={() => setPhoneModalOpen(false)}
          onVerified={handlePhoneVerified}
        />
      )}
    </div>
  )
}
