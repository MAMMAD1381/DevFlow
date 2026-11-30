import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import { formatDate, validateExampleSentence, validateWordText } from '../lib/format'
import type { WordCreate, WordPaginatedResponse, WordResponse } from '../types/api'

const PAGE_SIZE = 20

interface NewWordForm {
  word: string
  meaning: string
  example_sentence: string
}

type WordFormErrors = Partial<Record<keyof NewWordForm, string>>

export default function WordsPage() {
  const { token } = useAuth()
  const navigate = useNavigate()
  const [words, setWords] = useState<WordResponse[]>([])
  const [searchInput, setSearchInput] = useState('')
  const [activeQuery, setActiveQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [isAddOpen, setIsAddOpen] = useState(false)
  const [newWord, setNewWord] = useState<NewWordForm>({
    word: '',
    meaning: '',
    example_sentence: '',
  })
  const [formErrors, setFormErrors] = useState<WordFormErrors>({})
  const [creating, setCreating] = useState(false)
  const [createSuccess, setCreateSuccess] = useState('')

  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  const loadWords = useCallback(async (newOffset: number, query: string): Promise<void> => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (query) params.set('q', query)
      params.set('offset', String(newOffset))
      params.set('limit', String(PAGE_SIZE))
      const data = await apiRequest<WordPaginatedResponse>(`/words?${params.toString()}`)
      setWords(data.items)
      setTotal(data.total)
      setOffset(newOffset)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load words.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    void loadWords(0, '')
  }, [token, navigate, loadWords])

  const handleSearchSubmit = (e: FormEvent<HTMLFormElement>): void => {
    e.preventDefault()
    const trimmed = searchInput.trim()
    setActiveQuery(trimmed)
    setConfirmDeleteId(null)
    void loadWords(0, trimmed)
  }

  const handleClearSearch = (): void => {
    setSearchInput('')
    setActiveQuery('')
    setConfirmDeleteId(null)
    void loadWords(0, '')
  }

  const handleFormChange = (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>): void => {
    const { name, value } = e.target
    const key = name as keyof NewWordForm
    setNewWord((prev) => ({ ...prev, [key]: value }))
    if (formErrors[key]) {
      setFormErrors((prev) => ({ ...prev, [key]: undefined }))
    }
  }

  const handleCreateWord = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const nextErrors: WordFormErrors = {
      word: validateWordText(newWord.word, 'Word', 100),
      meaning: validateWordText(newWord.meaning, 'Meaning', 1000),
      example_sentence: validateExampleSentence(newWord.example_sentence),
    }
    setFormErrors(nextErrors)
    if (Object.values(nextErrors).some(Boolean)) return

    setCreating(true)
    setError('')
    setCreateSuccess('')
    try {
      const trimmedExample = newWord.example_sentence.trim()
      const payload: WordCreate = {
        word: newWord.word.trim(),
        meaning: newWord.meaning.trim(),
        example_sentence: trimmedExample || null,
      }
      await apiRequest<WordResponse>('/words', {
        method: 'POST',
        json: payload,
      })
      setNewWord({ word: '', meaning: '', example_sentence: '' })
      setFormErrors({})
      setCreateSuccess(`Added "${payload.word}" to your vocabulary.`)
      await loadWords(0, activeQuery)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to add word.'))
    } finally {
      setCreating(false)
    }
  }

  const handleDeleteWord = async (id: number): Promise<void> => {
    setDeletingId(id)
    setError('')
    try {
      await apiRequest(`/words/${id}`, { method: 'DELETE' })
      setConfirmDeleteId(null)
      const nextOffset = words.length === 1 && offset > 0 ? Math.max(0, offset - PAGE_SIZE) : offset
      await loadWords(nextOffset, activeQuery)
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to delete word.'))
    } finally {
      setDeletingId(null)
    }
  }

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Vocabulary</h1>
          <p className="text-sm text-slate-600">
            <span className="font-mono tabular-nums">{total}</span> {total === 1 ? 'word' : 'words'}
            {activeQuery ? ` matching "${activeQuery}"` : ' saved'}
          </p>
        </div>

        <button
          type="button"
          aria-expanded={isAddOpen}
          onClick={() => {
            setIsAddOpen((prev) => !prev)
            setCreateSuccess('')
          }}
          className="shrink-0 rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium whitespace-nowrap text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none"
        >
          {isAddOpen ? 'Close form' : 'Add word'}
        </button>
      </div>

      {isAddOpen && (
        <section
          aria-label="Add new word"
          className="rounded-xl border border-slate-200 bg-white p-6"
        >
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-950">Add a new word</h2>
          </div>

          {createSuccess && (
            <div
              className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800"
              role="status"
            >
              {createSuccess}
            </div>
          )}

          <form onSubmit={handleCreateWord} noValidate className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="new-word"
                  className="mb-1.5 block text-sm font-medium text-slate-800"
                >
                  Word
                </label>
                <input
                  id="new-word"
                  name="word"
                  value={newWord.word}
                  onChange={handleFormChange}
                  placeholder="e.g. ubiquitous"
                  aria-invalid={Boolean(formErrors.word)}
                  aria-describedby={formErrors.word ? 'new-word-error' : undefined}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {formErrors.word && (
                  <p id="new-word-error" className="mt-1 text-xs text-red-600">
                    {formErrors.word}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="new-meaning"
                  className="mb-1.5 block text-sm font-medium text-slate-800"
                >
                  Meaning
                </label>
                <input
                  id="new-meaning"
                  name="meaning"
                  value={newWord.meaning}
                  onChange={handleFormChange}
                  placeholder="e.g. present or found everywhere"
                  aria-invalid={Boolean(formErrors.meaning)}
                  aria-describedby={fieldId('new-meaning-error', formErrors.meaning)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
                />
                {formErrors.meaning && (
                  <p id="new-meaning-error" className="mt-1 text-xs text-red-600">
                    {formErrors.meaning}
                  </p>
                )}
              </div>
            </div>

            <div>
              <label
                htmlFor="new-example"
                className="mb-1.5 block text-sm font-medium text-slate-800"
              >
                Example sentence (optional)
              </label>
              <input
                id="new-example"
                name="example_sentence"
                value={newWord.example_sentence}
                onChange={handleFormChange}
                placeholder="e.g. Smartphones have become ubiquitous in daily life."
                aria-invalid={Boolean(formErrors.example_sentence)}
                aria-describedby={
                  formErrors.example_sentence ? 'new-example-error' : 'new-example-hint'
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500"
              />
              {formErrors.example_sentence ? (
                <p id="new-example-error" className="mt-1 text-xs text-red-600">
                  {formErrors.example_sentence}
                </p>
              ) : (
                <p id="new-example-hint" className="mt-1 text-xs text-slate-500">
                  Optional context sentence up to 500 characters.
                </p>
              )}
            </div>

            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={creating}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {creating ? 'Saving...' : 'Save word'}
              </button>
              <button
                type="button"
                onClick={() => setIsAddOpen(false)}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2">
        <label htmlFor="word-search" className="sr-only">
          Search vocabulary
        </label>
        <input
          id="word-search"
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          placeholder="Search words or meanings..."
          className="min-w-52 flex-1 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none"
        />
        <button
          type="submit"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium whitespace-nowrap text-slate-800 hover:bg-slate-100"
        >
          Search
        </button>
        {(searchInput || activeQuery) && (
          <button
            type="button"
            onClick={handleClearSearch}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium whitespace-nowrap text-slate-600 hover:bg-slate-100"
          >
            Clear
          </button>
        )}
        <button
          type="button"
          onClick={() => void loadWords(offset, activeQuery)}
          className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium whitespace-nowrap text-slate-700 hover:bg-slate-100"
        >
          Refresh
        </button>
      </form>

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
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
        </div>
      ) : words.length > 0 ? (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-700">
                <tr>
                  <th className="px-4 py-3 font-semibold">Word</th>
                  <th className="px-4 py-3 font-semibold">Meaning</th>
                  <th className="px-4 py-3 font-semibold">Example</th>
                  <th className="px-4 py-3 font-semibold">Added</th>
                  <th className="px-4 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {words.map((w) => (
                  <tr key={w.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-semibold text-slate-950">{w.word}</td>
                    <td className="px-4 py-3 text-slate-700">{w.meaning}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {w.example_sentence ?? <span className="text-slate-400">None</span>}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs whitespace-nowrap text-slate-500 tabular-nums">
                      {formatDate(w.created_at, '-')}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {confirmDeleteId === w.id ? (
                        <span className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            disabled={deletingId === w.id}
                            onClick={() => void handleDeleteWord(w.id)}
                            className="text-xs font-semibold text-red-700 hover:underline disabled:opacity-60"
                          >
                            {deletingId === w.id ? 'Deleting...' : 'Confirm'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="text-xs text-slate-600 hover:underline"
                          >
                            Cancel
                          </button>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-3">
                          <Link
                            to={`/words/${w.id}/edit`}
                            className="font-medium text-blue-700 hover:underline"
                          >
                            Edit
                          </Link>
                          <Link
                            to={`/words/${w.id}/reviews`}
                            className="font-medium text-slate-700 hover:underline"
                          >
                            History
                          </Link>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(w.id)}
                            className="font-medium text-red-600 hover:underline"
                          >
                            Delete
                          </button>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
            <span className="font-mono text-xs tabular-nums">
              Page {currentPage} of {totalPages} &middot; {total} total
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset <= 0}
                onClick={() => void loadWords(Math.max(0, offset - PAGE_SIZE), activeQuery)}
                className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => void loadWords(offset + PAGE_SIZE, activeQuery)}
                className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white px-6 py-12 text-center">
          {activeQuery ? (
            <div className="space-y-3">
              <p className="text-base font-medium text-slate-900">
                No words matched &ldquo;{activeQuery}&rdquo;.
              </p>
              <button
                type="button"
                onClick={handleClearSearch}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Clear search
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-base font-medium text-slate-900">Your vocabulary list is empty.</p>
              <p className="text-sm text-slate-600">
                Add your first English word to begin spaced-repetition practice.
              </p>
              <button
                type="button"
                onClick={() => setIsAddOpen(true)}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
              >
                Add your first word
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function fieldId(id: string, err?: string): string | undefined {
  return err ? id : undefined
}
