import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, normalizeApiError } from '../lib/api'
import type { ApiErrorBody, WordCreate, WordPaginatedResponse, WordResponse } from '../types/api'

const PAGE_SIZE = 20

interface NewWordForm {
  word: string
  meaning: string
  example_sentence: string
}

export default function WordsPage() {
  const { token } = useAuth()
  const [words, setWords] = useState<WordResponse[]>([])
  const [newWord, setNewWord] = useState<NewWordForm>({
    word: '',
    meaning: '',
    example_sentence: '',
  })
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const loadWords = useCallback(
    async (newOffset = 0, query = search): Promise<void> => {
      setLoading(true)
      setError('')
      try {
        const params = new URLSearchParams()
        if (query) params.set('q', query)
        params.set('offset', String(newOffset))
        params.set('limit', String(PAGE_SIZE))
        const res = await apiRequest(`/words?${params.toString()}`)
        const data = (await res.json()) as WordPaginatedResponse
        setWords(data.items)
        setTotal(data.total)
        setOffset(newOffset)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load words')
      } finally {
        setLoading(false)
      }
    },
    [search],
  )

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadWords(0, '')
  }, [token, navigate, loadWords])

  const handleChange = (e: ChangeEvent<HTMLInputElement>): void => {
    const { name, value } = e.target
    setNewWord((prev) => ({ ...prev, [name]: value }))
  }

  const handleCreateWord = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    try {
      const payload: WordCreate = {
        word: newWord.word,
        meaning: newWord.meaning,
        example_sentence: newWord.example_sentence || null,
      }
      const res = await apiRequest('/words', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        setNewWord({ word: '', meaning: '', example_sentence: '' })
        await loadWords(0, search)
      } else {
        const err = (await res.json()) as ApiErrorBody
        setError(normalizeApiError(err.detail, 'Failed to create word'))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create word')
    }
  }

  const deleteWord = async (id: number): Promise<void> => {
    if (!confirm('Delete this word?')) return
    try {
      const res = await apiRequest(`/words/${id}`, { method: 'DELETE' })
      if (res.ok) await loadWords(offset, search)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete word')
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-slate-900">My Vocabulary</h2>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          void loadWords(0, search)
        }}
        className="flex flex-wrap gap-2"
      >
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search words..."
          className="min-w-48 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Search
        </button>
        <button
          type="button"
          onClick={() => void loadWords(offset, search)}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </form>

      {error && (
        <div className="rounded-lg bg-red-100 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <p className="py-8 text-center text-sm text-slate-500">Loading...</p>
      ) : words.length > 0 ? (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-slate-50 text-slate-700">
                <tr>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Word</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Meaning</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Example</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody>
                {words.map((w) => (
                  <tr key={w.id} className="border-b border-slate-100 last:border-b-0">
                    <td className="px-4 py-3 font-semibold text-slate-900">{w.word}</td>
                    <td className="px-4 py-3 text-slate-700">{w.meaning}</td>
                    <td className="px-4 py-3 text-slate-600">{w.example_sentence ?? '?'}</td>
                    <td className="space-x-3 px-4 py-3">
                      <Link to={`/words/${w.id}/edit`} className="text-blue-600 hover:underline">
                        Edit
                      </Link>
                      <Link to={`/words/${w.id}/reviews`} className="text-blue-600 hover:underline">
                        History
                      </Link>
                      <button
                        type="button"
                        onClick={() => void deleteWord(w.id)}
                        className="text-red-600 hover:underline"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-sm text-slate-600">
            <span>
              Total: {total} | Page {Math.floor(offset / PAGE_SIZE) + 1} of{' '}
              {Math.max(1, Math.ceil(total / PAGE_SIZE))}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={offset <= 0}
                onClick={() => void loadWords(Math.max(0, offset - PAGE_SIZE), search)}
                className="rounded border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
              >
                Prev
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => void loadWords(offset + PAGE_SIZE, search)}
                className="rounded border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </>
      ) : (
        <p className="py-8 text-center text-sm text-slate-500">
          No words yet. Add your first word below.
        </p>
      )}

      <div className="space-y-3">
        <h3 className="text-lg font-semibold text-slate-900">Add New Word</h3>
        <form
          onSubmit={handleCreateWord}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div>
            <label htmlFor="new-word" className="mb-1 block text-sm font-medium text-slate-700">
              Word
            </label>
            <input
              id="new-word"
              name="word"
              value={newWord.word}
              onChange={handleChange}
              required
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="new-meaning" className="mb-1 block text-sm font-medium text-slate-700">
              Meaning
            </label>
            <input
              id="new-meaning"
              name="meaning"
              value={newWord.meaning}
              onChange={handleChange}
              required
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="new-example" className="mb-1 block text-sm font-medium text-slate-700">
              Example Sentence (optional)
            </label>
            <input
              id="new-example"
              name="example_sentence"
              value={newWord.example_sentence}
              onChange={handleChange}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Add Word
          </button>
        </form>
      </div>
    </div>
  )
}
