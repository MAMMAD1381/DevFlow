import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { formatDate, formatIntervalDays } from '../lib/format'
import type {
  DueWordPaginatedResponse,
  DueWordResponse,
  ReviewCreate,
  ReviewRating,
  ReviewResponse,
} from '../types/api'

const BATCH_SIZE = 20

const RATING_OPTIONS: Array<{
  rating: ReviewRating
  label: string
  shortcut: string
  hint: string
  style: string
}> = [
  {
    rating: 'again',
    label: 'Again',
    shortcut: '1',
    hint: 'Reset to today',
    style: 'border-red-300 bg-white text-red-700 hover:border-red-400 hover:bg-red-50',
  },
  {
    rating: 'good',
    label: 'Good',
    shortcut: '2',
    hint: 'Standard interval',
    style: 'border-blue-300 bg-white text-blue-700 hover:border-blue-400 hover:bg-blue-50',
  },
  {
    rating: 'easy',
    label: 'Easy',
    shortcut: '3',
    hint: 'Longer interval',
    style:
      'border-emerald-300 bg-white text-emerald-700 hover:border-emerald-400 hover:bg-emerald-50',
  },
]

export default function ReviewPage() {
  const { token } = useAuth()
  const navigate = useNavigate()

  const [queue, setQueue] = useState<DueWordResponse[]>([])
  const [totalDue, setTotalDue] = useState(0)
  const [batchOffset, setBatchOffset] = useState(0)
  const [isRevealed, setIsRevealed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [reviewedCount, setReviewedCount] = useState(0)

  const loadDueBatch = useCallback(async (offset: number): Promise<void> => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({
        offset: String(offset),
        limit: String(BATCH_SIZE),
      })
      const data = await apiRequest<DueWordPaginatedResponse>(`/words/due?${params.toString()}`)
      setQueue(data.items)
      setTotalDue(data.total)
      setBatchOffset(offset)
      setIsRevealed(false)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load due words.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadDueBatch(0)
  }, [token, navigate, loadDueBatch])

  const currentCard = queue[0] ?? null

  const handleRate = useCallback(
    async (rating: ReviewRating): Promise<void> => {
      if (!currentCard || submitting) return
      setSubmitting(true)
      setError('')
      try {
        const payload: ReviewCreate = { rating }
        const res = await apiRequest<ReviewResponse>(`/words/${currentCard.id}/review`, {
          method: 'POST',
          json: payload,
        })

        setReviewedCount((prev) => prev + 1)
        setIsRevealed(false)

        if (rating === 'again') {
          setFeedback(
            `"${currentCard.word}" marked Again - placed at the end of this session to retry.`,
          )
          const requeuedCard: DueWordResponse = {
            ...currentCard,
            interval_days: res.new_interval_days,
            next_review_at: res.next_review_at,
          }
          setQueue((prev) => [...prev.slice(1), requeuedCard])
        } else {
          const scheduleNote =
            res.next_review_at !== null
              ? `${formatIntervalDays(res.new_interval_days)} (${formatDate(res.next_review_at, 'Due now')})`
              : formatIntervalDays(res.new_interval_days)
          setFeedback(`"${currentCard.word}" scheduled for ${scheduleNote}.`)

          const remaining = queue.slice(1)
          if (remaining.length > 0) {
            setQueue(remaining)
            setTotalDue((prev) => Math.max(0, prev - 1))
          } else {
            await loadDueBatch(0)
          }
        }
      } catch (err) {
        setError(getErrorMessage(err, 'Failed to submit review.'))
      } finally {
        setSubmitting(false)
      }
    },
    [currentCard, submitting, queue, loadDueBatch],
  )

  useEffect(() => {
    if (!currentCard || loading || submitting) return

    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.metaKey || event.ctrlKey || event.altKey) return
      const tag = (event.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'BUTTON') return

      if (!isRevealed && (event.key === ' ' || event.key === 'Enter')) {
        event.preventDefault()
        setIsRevealed(true)
        return
      }

      if (isRevealed) {
        if (event.key === '1') void handleRate('again')
        if (event.key === '2') void handleRate('good')
        if (event.key === '3') void handleRate('easy')
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [currentCard, loading, submitting, isRevealed, handleRate])

  const batchCount = Math.max(1, Math.ceil(totalDue / BATCH_SIZE))
  const currentBatchPage = Math.floor(batchOffset / BATCH_SIZE) + 1
  const exampleText = currentCard?.example_sentence?.trim() ?? ''

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Review Session</h1>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="font-mono tabular-nums">{totalDue} due</span>
            <span aria-hidden="true">/</span>
            <span className="font-mono tabular-nums">{reviewedCount} reviewed this session</span>
          </div>
        </div>

        <Link
          to="/words"
          className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium whitespace-nowrap text-slate-700 hover:bg-slate-100"
        >
          Manage words
        </Link>
      </div>

      {error && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {feedback && (
        <div
          className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600"
          role="status"
        >
          {feedback}
        </div>
      )}

      {loading ? (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-8">
          <div className="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
          <div className="h-10 w-1/2 animate-pulse rounded bg-slate-200" />
          <div className="h-10 w-36 animate-pulse rounded bg-slate-100" />
        </div>
      ) : !currentCard ? (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-8 text-center">
          <h2 className="text-xl font-semibold text-slate-950">
            {reviewedCount > 0 ? 'Session complete' : 'No words due right now'}
          </h2>
          <p className="text-sm text-slate-600">
            {reviewedCount > 0
              ? `You completed ${reviewedCount} ${reviewedCount === 1 ? 'review' : 'reviews'} in this session.`
              : 'All saved cards are scheduled for later. Add new words or check back when cards come due.'}
          </p>
          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => void loadDueBatch(0)}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Refresh due queue
            </button>
            <Link
              to="/words"
              className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
            >
              Go to Vocabulary
            </Link>
          </div>
        </div>
      ) : (
        <>
          <article className="rounded-xl border border-slate-200 bg-white p-6 sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4 text-xs text-slate-500">
              <span className="font-mono tabular-nums">
                Card 1 of {queue.length} in current batch
              </span>
              <div className="flex items-center gap-2 font-mono tabular-nums">
                <span>
                  {currentCard.interval_days === 0
                    ? 'New card'
                    : `Interval: ${formatIntervalDays(currentCard.interval_days)}`}
                </span>
                <span aria-hidden="true">/</span>
                <span>{formatDate(currentCard.next_review_at, 'Due now')}</span>
              </div>
            </div>

            <div className="py-8 text-center">
              <p className="text-xs font-medium text-slate-400">Recall the meaning</p>
              <h2 className="mt-2 text-3xl font-bold tracking-tight text-balance text-slate-950 sm:text-4xl">
                {currentCard.word}
              </h2>
            </div>

            {!isRevealed ? (
              <div className="flex flex-col items-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsRevealed(true)}
                  className="rounded-lg bg-blue-700 px-6 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none"
                >
                  Show answer
                </button>
                <p className="text-xs text-slate-400">Press Space to reveal</p>
              </div>
            ) : (
              <div className="space-y-6 border-t border-slate-100 pt-6">
                <div className="space-y-2 text-center">
                  <p className="text-xs font-medium text-slate-400">Meaning</p>
                  <p className="text-lg font-medium text-slate-900">{currentCard.meaning}</p>
                  {exampleText !== '' && (
                    <p className="pt-1 text-sm text-slate-600 italic">{exampleText}</p>
                  )}
                </div>

                <div className="space-y-2">
                  <p className="text-center text-xs text-slate-500">
                    How well did you recall this word?
                  </p>
                  <div className="grid gap-3 sm:grid-cols-3">
                    {RATING_OPTIONS.map((opt) => (
                      <button
                        key={opt.rating}
                        type="button"
                        disabled={submitting}
                        onClick={() => void handleRate(opt.rating)}
                        className={`flex flex-col items-center rounded-lg border px-4 py-3 text-center transition-colors focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60 ${opt.style}`}
                      >
                        <span className="text-sm font-semibold">{opt.label}</span>
                        <span className="mt-0.5 text-xs text-slate-500">
                          {opt.hint} ({opt.shortcut})
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </article>

          {totalDue > BATCH_SIZE && (
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span className="font-mono tabular-nums">
                Batch {currentBatchPage} of {batchCount}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={batchOffset <= 0}
                  onClick={() => void loadDueBatch(Math.max(0, batchOffset - BATCH_SIZE))}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                >
                  Previous batch
                </button>
                <button
                  type="button"
                  disabled={batchOffset + BATCH_SIZE >= totalDue}
                  onClick={() => void loadDueBatch(batchOffset + BATCH_SIZE)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                >
                  Next batch
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
