import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { formatDate } from '../lib/format'
import type { UserResponse } from '../types/api'

const PAGE_SIZE = 20

export default function AdminPage() {
  const { token, user } = useAuth()
  const [users, setUsers] = useState<UserResponse[]>([])
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const loadUsers = useCallback(async (newOffset = 0): Promise<void> => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({
        offset: String(newOffset),
        limit: String(PAGE_SIZE),
      })
      const data = await apiRequest<UserResponse[]>(`/admin/users?${params.toString()}`)
      setUsers(data)
      setOffset(newOffset)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load users.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    if (!user || user.role !== 'admin') {
      navigate('/')
      return
    }
    void loadUsers(0)
  }, [token, user, navigate, loadUsers])

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">User Directory</h1>
          <p className="text-sm text-slate-600">
            Showing page <span className="font-mono tabular-nums">{currentPage}</span> of registered
            accounts.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadUsers(offset)}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium whitespace-nowrap text-slate-700 hover:bg-slate-100"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-6">
          <div className="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
        </div>
      ) : users.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No users found on this page.
        </div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-700">
                <tr>
                  <th className="px-4 py-3 font-semibold">ID</th>
                  <th className="px-4 py-3 font-semibold">Username</th>
                  <th className="px-4 py-3 font-semibold">Email</th>
                  <th className="px-4 py-3 font-semibold">Role</th>
                  <th className="px-4 py-3 font-semibold">Phone</th>
                  <th className="px-4 py-3 font-semibold">Joined</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono text-xs text-slate-500 tabular-nums">
                      {u.id}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-950">{u.username}</td>
                    <td className="px-4 py-3 text-slate-700">{u.email}</td>
                    <td className="px-4 py-3 capitalize text-slate-700">{u.role}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600 tabular-nums">
                      {u.phone ?? '-'}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs whitespace-nowrap text-slate-500 tabular-nums">
                      {formatDate(u.created_at, '-')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-xs text-slate-600">
            <span className="font-mono tabular-nums">
              Page {currentPage} &middot; {users.length} {users.length === 1 ? 'row' : 'rows'}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={offset <= 0}
                onClick={() => void loadUsers(Math.max(0, offset - PAGE_SIZE))}
                className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={users.length < PAGE_SIZE}
                onClick={() => void loadUsers(offset + PAGE_SIZE)}
                className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
