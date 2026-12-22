import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import type { WordPaginatedResponse, WordResponse } from '../types/api'
import EditWordPage from './EditWordPage'
import WordsPage from './WordsPage'

const sampleWords: WordResponse[] = [
  {
    id: 1,
    user_id: 1,
    word: 'ephemeral',
    meaning: 'lasting for a very short time',
    example_sentence: null,
    created_at: '2026-01-10T00:00:00Z',
  },
  {
    id: 2,
    user_id: 1,
    word: 'ubiquitous',
    meaning: 'present everywhere',
    example_sentence: 'Smartphones are ubiquitous.',
    created_at: '2026-01-11T00:00:00Z',
  },
]

function renderWithRouter(initialEntry: string) {
  const authValue: AuthContextValue = {
    token: 'test-access-token',
    refreshToken: 'test-refresh-token',
    user: {
      id: 1,
      username: 'ali',
      email: 'ali@example.com',
      email_verified: true,
      role: 'user',
      phone: null,
      phone_verified: false,
      has_password: true,
      created_at: '2026-01-01T00:00:00Z',
    },
    sessionMessage: null,
    notifications: [],
    login: vi.fn(),
    logout: vi.fn(),
    updateUser: vi.fn(),
    clearSessionMessage: vi.fn(),
    dismissNotification: vi.fn(),
    clearNotifications: vi.fn(),
  }

  localStorage.setItem('access_token', 'test-access-token')

  return render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/words" element={<WordsPage />} />
          <Route path="/words/:id/edit" element={<EditWordPage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('WordsPage and EditWordPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('creates a word with optional example_sentence=null and renders 422 errors cleanly', async () => {
    const user = userEvent.setup()
    let words = [...sampleWords]
    let failNextCreate = true

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.includes('/api/v1/words') && method === 'GET') {
        const res: WordPaginatedResponse = {
          items: words,
          total: words.length,
          offset: 0,
          limit: 20,
        }
        return new Response(JSON.stringify(res), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/words') && method === 'POST') {
        if (failNextCreate) {
          failNextCreate = false
          return new Response(
            JSON.stringify({
              detail: [{ loc: ['body', 'word'], msg: 'Word already exists', type: 'value_error' }],
            }),
            { status: 422, headers: { 'Content-Type': 'application/json' } },
          )
        }
        const body = JSON.parse(String(init?.body)) as {
          word: string
          meaning: string
          example_sentence: string | null
        }
        expect(body).toEqual({
          word: 'lucid',
          meaning: 'clear and easy to understand',
          example_sentence: null,
        })
        const created: WordResponse = {
          id: 3,
          user_id: 1,
          word: body.word,
          meaning: body.meaning,
          example_sentence: body.example_sentence,
          created_at: '2026-01-12T00:00:00Z',
        }
        words = [created, ...words]
        return new Response(JSON.stringify(created), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    renderWithRouter('/words')

    expect(await screen.findByText('ephemeral')).toBeInTheDocument()
    expect(screen.getByText('None')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Add word' }))
    const exampleInput = screen.getByLabelText('Example sentence (optional)')
    expect(exampleInput).not.toBeRequired()

    await user.type(screen.getByLabelText('Word'), 'lucid')
    await user.type(screen.getByLabelText('Meaning'), 'clear and easy to understand')
    await user.click(screen.getByRole('button', { name: 'Save word' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('word: Word already exists')

    await user.click(screen.getByRole('button', { name: 'Save word' }))
    expect(await screen.findByText('Added "lucid" to your vocabulary.')).toBeInTheDocument()
    expect(screen.getByText('lucid')).toBeInTheDocument()
  })

  it('supports searching, clearing search, and inline deleting a word', async () => {
    const user = userEvent.setup()
    let words = [...sampleWords]

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.includes('/api/v1/words?') && method === 'GET') {
        const query = new URL(url, 'http://localhost').searchParams.get('q') ?? ''
        const filtered = query ? words.filter((w) => w.word.includes(query)) : words
        return new Response(
          JSON.stringify({ items: filtered, total: filtered.length, offset: 0, limit: 20 }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }

      if (url.endsWith('/api/v1/words/1') && method === 'DELETE') {
        words = words.filter((w) => w.id !== 1)
        return new Response(null, { status: 204 })
      }

      return new Response('Not found', { status: 404 })
    })

    renderWithRouter('/words')
    expect(await screen.findByText('ephemeral')).toBeInTheDocument()

    await user.type(screen.getByPlaceholderText('Search words or meanings...'), 'ubiquitous')
    await user.click(screen.getByRole('button', { name: 'Search' }))

    await waitFor(() => expect(screen.queryByText('ephemeral')).not.toBeInTheDocument())
    expect(screen.getByText('ubiquitous')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear' }))
    expect(await screen.findByText('ephemeral')).toBeInTheDocument()

    const deleteButtons = screen.getAllByRole('button', { name: 'Delete' })
    await user.click(deleteButtons[0]!)
    await user.click(screen.getByRole('button', { name: 'Confirm' }))

    await waitFor(() => expect(screen.queryByText('ephemeral')).not.toBeInTheDocument())
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/words\/1$/),
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('allows clearing optional example_sentence to null on EditWordPage', async () => {
    const user = userEvent.setup()

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/words/2') && method === 'GET') {
        return new Response(JSON.stringify(sampleWords[1]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.includes('/api/v1/words/2/reviews') && method === 'GET') {
        return new Response(JSON.stringify({ items: [], total: 0, offset: 0, limit: 10 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/words/2') && method === 'PATCH') {
        const body = JSON.parse(String(init?.body)) as { example_sentence: string | null }
        expect(body.example_sentence).toBeNull()
        return new Response(JSON.stringify({ ...sampleWords[1], example_sentence: null }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    renderWithRouter('/words/2/edit')

    expect(await screen.findByDisplayValue('Smartphones are ubiquitous.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Clear example' }))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Changes saved.')).toBeInTheDocument()
    expect(screen.getByLabelText('Example sentence (optional)')).toHaveValue('')
  })
})
