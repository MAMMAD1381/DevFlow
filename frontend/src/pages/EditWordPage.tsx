import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, normalizeApiError } from '../lib/api'
import type {
  ApiErrorBody,
  ReviewHistoryPaginatedResponse,
  ReviewHistoryResponse,
  WordResponse,
  WordUpdate,
} from '../types/api'

interface WordFormState {
  word: string
  meaning: string
  example_sentence: string
}

export default function EditWordPage() {
  const { token } = useAuth()
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [word, setWord] = useState<WordFormState>({
    word: '',
    meaning: '',
    example_sentence: '',
  })
  const [reviews, setReviews] = useState<ReviewHistoryResponse[]>([])
  const [error, setError] = useState('')

  const loadWord = useCallback(async (): Promise<void> => {
    if (!id) return
    try {
      const res = await apiRequest(`/words/${id}`)
      if (!res.ok) throw new Error('Failed to load word')
      const data = (await res.json()) as WordResponse
      setWord({
        word: data.word,
        meaning: data.meaning,
        example_sentence: data.example_sentence ?? '',
      })
      const r = await apiRequest(`/words/${id}/reviews`)
      if (r.ok) {
        const revData = (await r.json()) as ReviewHistoryPaginatedResponse
        setReviews(revData.items)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load word')
    }
  }, [id])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadWord()
  }, [token, navigate, loadWord])

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    setWord((prev) => ({ ...prev, [name]: value }))
  }

  const handleSubmit = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    if (!id) return
    try {
      const payload: WordUpdate = {
        word: word.word,
        meaning: word.meaning,
        example_sentence: word.example_sentence || null,
      }
      const res = await apiRequest(`/words/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        navigate('/words')
      } else {
        const err = (await res.json()) as ApiErrorBody
        setError(normalizeApiError(err.detail, 'Failed to update word'))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update word')
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-slate-900">Edit Word</h2>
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
          <label htmlFor="edit-word" className="mb-1 block text-sm font-medium text-slate-700">
            Word
          </label>
          <input
            id="edit-word"
            name="word"
            value={word.word}
            onChange={handleChange}
            required
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="edit-meaning" className="mb-1 block text-sm font-medium text-slate-700">
            Meaning
          </label>
          <input
            id="edit-meaning"
            name="meaning"
            value={word.meaning}
            onChange={handleChange}
            required
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="edit-example" className="mb-1 block text-sm font-medium text-slate-700">
            Example Sentence
          </label>
          <input
            id="edit-example"
            name="example_sentence"
            value={word.example_sentence}
            onChange={handleChange}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Save Changes
          </button>
          <Link to="/words" className="text-sm text-slate-600 hover:underline">
            Cancel
          </Link>
        </div>
      </form>

      <div className="space-y-3">
        <h3 className="text-lg font-semibold text-slate-900">Review History</h3>
        {reviews.length === 0 ? (
          <p className="text-sm text-slate-500">No reviews yet.</p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-slate-50 text-slate-700">
                <tr>
                  <th className="border-b border-slate-200 px-4 py-2 font-semibold">Rating</th>
                  <th className="border-b border-slate-200 px-4 py-2 font-semibold">
                    Interval Before
                  </th>
                  <th className="border-b border-slate-200 px-4 py-2 font-semibold">
                    Interval After
                  </th>
                  <th className="border-b border-slate-200 px-4 py-2 font-semibold">Reviewed At</th>
                </tr>
              </thead>
              <tbody>
                {reviews.map((r, i) => (
                  <tr key={`${r.reviewed_at}-${i}`} className="border-b border-slate-100">
                    <td className="px-4 py-2">{r.rating}</td>
                    <td className="px-4 py-2">{r.interval_before}</td>
                    <td className="px-4 py-2">{r.interval_after}</td>
                    <td className="px-4 py-2">{new Date(r.reviewed_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
