import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, normalizeApiError } from '../lib/api'
import type {
  ApiErrorBody,
  DueWordPaginatedResponse,
  DueWordResponse,
  ReviewCreate,
  ReviewRating,
} from '../types/api'

const RATINGS: ReviewRating[] = ['again', 'good', 'easy']

export default function ReviewPage() {
  const { token } = useAuth()
  const navigate = useNavigate()
  const [dueWords, setDueWords] = useState<DueWordResponse[]>([])
  const [selectedRating, setSelectedRating] = useState<Record<number, ReviewRating>>({})
  const [error, setError] = useState('')

  const loadDueWords = useCallback(async (): Promise<void> => {
    try {
      const res = await apiRequest('/words/due')
      const data = (await res.json()) as DueWordPaginatedResponse
      setDueWords(data.items)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load due words')
    }
  }, [])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadDueWords()
  }, [token, navigate, loadDueWords])

  const setRating = (id: number, rating: ReviewRating): void => {
    setSelectedRating((prev) => ({ ...prev, [id]: rating }))
  }

  const submitReview = async (id: number): Promise<void> => {
    const rating = selectedRating[id]
    if (!rating) return
    try {
      const payload: ReviewCreate = { rating }
      const res = await apiRequest(`/words/${id}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        setSelectedRating((prev) => {
          const next = { ...prev }
          delete next[id]
          return next
        })
        await loadDueWords()
      } else {
        const err = (await res.json()) as ApiErrorBody
        setError(normalizeApiError(err.detail, 'Failed to submit review'))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit review')
    }
  }

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold text-slate-900">Words Due for Review</h2>
      {error && (
        <div className="rounded-lg bg-red-100 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}
      {dueWords.length === 0 ? (
        <p className="py-8 text-center text-sm text-slate-500">
          No words due for review. Check back later!
        </p>
      ) : (
        dueWords.map((w) => (
          <div
            key={w.id}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex items-start justify-between gap-2">
              <strong className="text-lg text-slate-900">{w.word}</strong>
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                {w.next_review_at ? new Date(w.next_review_at).toLocaleDateString() : 'Due now'}
              </span>
            </div>
            <p className="text-slate-700">{w.meaning}</p>
            {w.example_sentence && (
              <p className="text-sm text-slate-600 italic">&ldquo;{w.example_sentence}&rdquo;</p>
            )}
            <div className="flex gap-2">
              {RATINGS.map((r) => {
                const isSelected = selectedRating[w.id] === r
                return (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setRating(w.id, r)}
                    className={`flex-1 rounded-lg border px-3 py-2 text-sm font-medium capitalize ${
                      isSelected
                        ? 'border-blue-600 bg-blue-600 text-white'
                        : 'border-slate-300 bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {r}
                  </button>
                )
              })}
            </div>
            {selectedRating[w.id] && (
              <button
                type="button"
                onClick={() => void submitReview(w.id)}
                className="rounded-lg bg-slate-700 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
              >
                Submit Review
              </button>
            )}
          </div>
        ))
      )}
    </div>
  )
}
