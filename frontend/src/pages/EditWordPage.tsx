import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import {
  formatDateTime,
  formatIntervalDays,
  validateExampleSentence,
  validateWordText,
} from '../lib/format'
import type {
  ReviewHistoryPaginatedResponse,
  ReviewHistoryResponse,
  WordResponse,
  WordUpdate,
} from '../types/api'

const HISTORY_PAGE_SIZE = 10

interface WordFormState {
  word: string
  meaning: string
  example_sentence: string
}

type WordFormErrors = Partial<Record<keyof WordFormState, string>>

export default function EditWordPage() {
  const { token } = useAuth()
  const { id } = useParams<{ id: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  const isHistoryView = location.pathname.endsWith('/reviews')

  const [form, setForm] = useState<WordFormState>({
    word: '',
    meaning: '',
    example_sentence: '',
  })
  const [formErrors, setFormErrors] = useState<WordFormErrors>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [reviews, setReviews] = useState<ReviewHistoryResponse[]>([])
  const [historyOffset, setHistoryOffset] = useState(0)
  const [historyTotal, setHistoryTotal] = useState(0)
  const [historyLoading, setHistoryLoading] = useState(false)

  const loadHistory = useCallback(
    async (newOffset: number): Promise<void> => {
      if (!id) return
      setHistoryLoading(true)
      try {
        const params = new URLSearchParams({
          offset: String(newOffset),
          limit: String(HISTORY_PAGE_SIZE),
        })
        const reviewData = await apiRequest<ReviewHistoryPaginatedResponse>(
          `/words/${id}/reviews?${params.toString()}`,
        )
        setReviews(reviewData.items)
        setHistoryTotal(reviewData.total)
        setHistoryOffset(newOffset)
      } catch (err) {
        setError(getErrorMessage(err, 'Failed to load review history.'))
      } finally {
        setHistoryLoading(false)
      }
    },
    [id],
  )

  const loadWordAndHistory = useCallback(async (): Promise<void> => {
    if (!id) return
    setLoading(true)
    setError('')
    try {
      const [wordData, reviewData] = await Promise.all([
        apiRequest<WordResponse>(`/words/${id}`),
        apiRequest<ReviewHistoryPaginatedResponse>(
          `/words/${id}/reviews?offset=0&limit=${HISTORY_PAGE_SIZE}`,
        ),
      ])
      setForm({
        word: wordData.word,
        meaning: wordData.meaning,
        example_sentence: wordData.example_sentence ?? '',
      })
      setReviews(reviewData.items)
      setHistoryTotal(reviewData.total)
      setHistoryOffset(0)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load word details.'))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadWordAndHistory()
  }, [token, navigate, loadWordAndHistory])

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    const key = name as keyof WordFormState
    setForm((prev) => ({ ...prev, [key]: value }))
    if (formErrors[key]) {
      setFormErrors((prev) => ({ ...prev, [key]: undefined }))
    }
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    if (!id) return
    const nextErrors: WordFormErrors = {
      word: validateWordText(form.word, 'Word', 100),
      meaning: validateWordText(form.meaning, 'Meaning', 1000),
      example_sentence: validateExampleSentence(form.example_sentence),
    }
    setFormErrors(nextErrors)
    if (Object.values(nextErrors).some(Boolean)) return

    setSaving(true)
    setError('')
    setSuccess('')
    try {
      const trimmedExample = form.example_sentence.trim()
      const payload: WordUpdate = {
        word: form.word.trim(),
        meaning: form.meaning.trim(),
        example_sentence: trimmedExample || null,
      }
      const updated = await apiRequest<WordResponse>(`/words/${id}`, {
        method: 'PATCH',
        json: payload,
      })
      setForm({
        word: updated.word,
        meaning: updated.meaning,
        example_sentence: updated.example_sentence ?? '',
      })
      setSuccess('Changes saved.')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to update word.'))
    } finally {
      setSaving(false)
    }
  }

  const historyPage = Math.floor(historyOffset / HISTORY_PAGE_SIZE) + 1
  const historyTotalPages = Math.max(1, Math.ceil(historyTotal / HISTORY_PAGE_SIZE))

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link to="/words" className="text-sm font-medium text-blue-700 hover:underline">
            Back to Vocabulary
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">
            {isHistoryView ? 'Word & Review History' : 'Edit Word'}
          </h1>
        </div>
      </div>

      {error && (
        <div
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {success && (
        <div
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          role="status"
        >
          {success}
        </div>
      )}

      {loading ? (
        <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
          <div className="h-5 w-1/4 animate-pulse rounded bg-slate-200" />
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
        </div>
      ) : (
        <>
          <form
            onSubmit={handleSubmit}
            noValidate
            className="space-y-5 rounded-xl border border-slate-200 bg-white p-6"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="edit-word"
                  className="mb-1.5 block text-sm font-medium text-slate-800"
                >
                  Word
                </label>
                <input
                  id="edit-word"
                  name="word"
                  value={form.word}
                  onChange={handleChange}
                  aria-invalid={Boolean(formErrors.word)}
                  aria-describedby={formErrors.word ? 'edit-word-error' : undefined}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {formErrors.word && (
                  <p id="edit-word-error" className="mt-1 text-xs text-red-600">
                    {formErrors.word}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="edit-meaning"
                  className="mb-1.5 block text-sm font-medium text-slate-800"
                >
                  Meaning
                </label>
                <input
                  id="edit-meaning"
                  name="meaning"
                  value={form.meaning}
                  onChange={handleChange}
                  aria-invalid={Boolean(formErrors.meaning)}
                  aria-describedby={formErrors.meaning ? 'edit-meaning-error' : undefined}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {formErrors.meaning && (
                  <p id="edit-meaning-error" className="mt-1 text-xs text-red-600">
                    {formErrors.meaning}
                  </p>
                )}
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="edit-example" className="block text-sm font-medium text-slate-800">
                  Example sentence (optional)
                </label>
                {form.example_sentence && (
                  <button
                    type="button"
                    onClick={() => setForm((prev) => ({ ...prev, example_sentence: '' }))}
                    className="text-xs font-medium text-slate-600 hover:text-slate-950 hover:underline"
                  >
                    Clear example
                  </button>
                )}
              </div>
              <input
                id="edit-example"
                name="example_sentence"
                value={form.example_sentence}
                onChange={handleChange}
                placeholder="Leave blank to omit example sentence"
                aria-invalid={Boolean(formErrors.example_sentence)}
                aria-describedby={formErrors.example_sentence ? 'edit-example-error' : undefined}
                className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
              />
              {formErrors.example_sentence && (
                <p id="edit-example-error" className="mt-1 text-xs text-red-600">
                  {formErrors.example_sentence}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {saving ? 'Saving...' : 'Save changes'}
              </button>
              <Link
                to="/words"
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Back to list
              </Link>
            </div>
          </form>

          <section aria-label="Review history" className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-950">Review history</h2>
              <span className="font-mono text-xs text-slate-500 tabular-nums">
                {historyTotal} {historyTotal === 1 ? 'review' : 'reviews'}
              </span>
            </div>

            {historyLoading ? (
              <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
                Loading review history...
              </div>
            ) : reviews.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
                No reviews recorded for this word yet.
              </div>
            ) : (
              <>
                <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-700">
                      <tr>
                        <th className="px-4 py-2.5 font-semibold">Rating</th>
                        <th className="px-4 py-2.5 font-semibold">Before</th>
                        <th className="px-4 py-2.5 font-semibold">After</th>
                        <th className="px-4 py-2.5 font-semibold">Reviewed at</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reviews.map((r, i) => (
                        <tr key={`${r.reviewed_at}-${i}`}>
                          <td className="px-4 py-2.5 font-medium capitalize text-slate-900">
                            {r.rating}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-slate-600 tabular-nums">
                            {formatIntervalDays(r.interval_before)}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-slate-900 tabular-nums">
                            {formatIntervalDays(r.interval_after)}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-slate-500 tabular-nums">
                            {formatDateTime(r.reviewed_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {historyTotal > HISTORY_PAGE_SIZE && (
                  <div className="flex items-center justify-between text-xs text-slate-600">
                    <span className="font-mono tabular-nums">
                      Page {historyPage} of {historyTotalPages}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={historyOffset <= 0}
                        onClick={() =>
                          void loadHistory(Math.max(0, historyOffset - HISTORY_PAGE_SIZE))
                        }
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        disabled={historyOffset + HISTORY_PAGE_SIZE >= historyTotal}
                        onClick={() => void loadHistory(historyOffset + HISTORY_PAGE_SIZE)}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        </>
      )}
    </div>
  )
}
