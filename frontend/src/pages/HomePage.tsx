import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import type { DueWordPaginatedResponse, WordPaginatedResponse } from '../types/api'

interface DashboardStats {
  totalWords: number
  dueWords: number
}

export default function HomePage() {
  const { token, user } = useAuth()
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!token) {
      setStats(null)
      setError('')
      return
    }

    let cancelled = false
    const loadStats = async (): Promise<void> => {
      setLoading(true)
      setError('')
      try {
        const [wordsRes, dueRes] = await Promise.all([
          apiRequest<WordPaginatedResponse>('/words?limit=1'),
          apiRequest<DueWordPaginatedResponse>('/words/due?limit=1'),
        ])
        if (!cancelled) {
          setStats({
            totalWords: wordsRes.total,
            dueWords: dueRes.total,
          })
        }
      } catch (err) {
        if (!cancelled) {
          setError(getErrorMessage(err, 'Could not load study summary.'))
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadStats()
    return () => {
      cancelled = true
    }
  }, [token])

  if (!token) {
    return (
      <div className="space-y-12 py-4 sm:py-8">
        <section className="max-w-3xl space-y-5">
          <h1 className="text-3xl font-bold tracking-tight text-balance text-slate-950 sm:text-4xl">
            Build lasting English vocabulary with active recall and spaced repetition.
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-slate-600">
            Save words with meanings and optional context sentences, review due cards before memory
            fades, and let intervals adapt automatically after every session.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link
              to="/signup"
              className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-medium whitespace-nowrap text-white transition-colors hover:bg-blue-800"
            >
              Create account
            </Link>
            <Link
              to="/login"
              className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium whitespace-nowrap text-slate-800 transition-colors hover:bg-slate-100"
            >
              Log in
            </Link>
          </div>
        </section>

        <section className="grid gap-6 border-t border-slate-200 pt-8 md:grid-cols-3">
          <div className="space-y-1.5">
            <h2 className="text-sm font-semibold text-slate-950">01. Capture words</h2>
            <p className="text-sm leading-relaxed text-slate-600">
              Store each new word with its definition and an optional real-world sentence.
            </p>
          </div>
          <div className="space-y-1.5">
            <h2 className="text-sm font-semibold text-slate-950">02. Recall first</h2>
            <p className="text-sm leading-relaxed text-slate-600">
              Test your memory on prompt-only flashcards before revealing the meaning and example.
            </p>
          </div>
          <div className="space-y-1.5">
            <h2 className="text-sm font-semibold text-slate-950">03. Scheduled intervals</h2>
            <p className="text-sm leading-relaxed text-slate-600">
              Rate each card Again, Good, or Easy to reset or multiply your next review window.
            </p>
          </div>
        </section>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      <section className="flex flex-col justify-between gap-6 rounded-xl border border-slate-200 bg-white p-6 sm:flex-row sm:items-center sm:p-8">
        <div className="space-y-2">
          <p className="text-sm text-slate-500">
            Welcome back{user?.username ? `, ${user.username}` : ''}
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-balance text-slate-950 sm:text-3xl">
            {loading
              ? 'Loading your study queue...'
              : stats && stats.dueWords > 0
                ? `${stats.dueWords} ${stats.dueWords === 1 ? 'word' : 'words'} due for review`
                : 'You are caught up on due reviews'}
          </h1>
          <p className="text-sm text-slate-600">
            {stats ? (
              <>
                <span className="font-mono tabular-nums">{stats.totalWords}</span> saved{' '}
                {stats.totalWords === 1 ? 'word' : 'words'} in your vocabulary deck.
              </>
            ) : (
              'Keep your vocabulary deck current with daily active recall.'
            )}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-3">
          <Link
            to="/review"
            className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-medium whitespace-nowrap text-white transition-colors hover:bg-blue-800"
          >
            {stats && stats.dueWords > 0 ? 'Start review session' : 'Open review queue'}
          </Link>
          <Link
            to="/words"
            className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium whitespace-nowrap text-slate-700 transition-colors hover:bg-slate-100"
          >
            Manage words
          </Link>
        </div>
      </section>

      {error && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {error}
        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">Due now</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-950 tabular-nums">
            {loading ? '-' : (stats?.dueWords ?? 0)}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">Total vocabulary</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-950 tabular-nums">
            {loading ? '-' : (stats?.totalWords ?? 0)}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">Account</p>
          <p className="mt-2 truncate text-base font-semibold text-slate-950">
            {user?.username ?? 'Active learner'}
          </p>
        </div>
      </section>
    </div>
  )
}
