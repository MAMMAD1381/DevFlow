import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import type { DueWordResponse, ReviewResponse } from '../types/api'
import ReviewPage from './ReviewPage'

const dueCards: DueWordResponse[] = [
  {
    id: 10,
    user_id: 1,
    word: 'concise',
    meaning: 'giving a lot of information clearly and briefly',
    example_sentence: null,
    interval_days: 0,
    next_review_at: null,
    created_at: '2026-01-10T00:00:00Z',
  },
  {
    id: 11,
    user_id: 1,
    word: 'resilient',
    meaning: 'able to recover quickly from difficulties',
    example_sentence: 'She stayed resilient during the outage.',
    interval_days: 3,
    next_review_at: '2026-02-01T00:00:00Z',
    created_at: '2026-01-11T00:00:00Z',
  },
]

function renderReviewPage() {
  const authValue: AuthContextValue = {
    token: 'test-access-token',
    refreshToken: 'test-refresh-token',
    user: null,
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
      <MemoryRouter>
        <ReviewPage />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('ReviewPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('reveals meaning safely for null example/date, requeues Again, and finishes Good ratings', async () => {
    const user = userEvent.setup()
    let dueFetchCount = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.includes('/api/v1/words/due') && method === 'GET') {
        dueFetchCount += 1
        const items = dueFetchCount === 1 ? dueCards : []
        return new Response(JSON.stringify({ items, total: items.length, offset: 0, limit: 20 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/words/10/review') && method === 'POST') {
        const payload = JSON.parse(String(init?.body)) as { rating: string }
        const res: ReviewResponse =
          payload.rating === 'again'
            ? {
                word_id: 10,
                rating: 'again',
                new_interval_days: 0,
                next_review_at: '2026-02-01T12:00:00Z',
              }
            : {
                word_id: 10,
                rating: 'good',
                new_interval_days: 1,
                next_review_at: '2026-02-02T12:00:00Z',
              }
        return new Response(JSON.stringify(res), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/words/11/review') && method === 'POST') {
        const res: ReviewResponse = {
          word_id: 11,
          rating: 'good',
          new_interval_days: 9,
          next_review_at: '2026-02-10T12:00:00Z',
        }
        return new Response(JSON.stringify(res), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    renderReviewPage()

    expect(await screen.findByRole('heading', { name: 'concise' })).toBeInTheDocument()
    expect(screen.getByText('Due now')).toBeInTheDocument()
    expect(screen.queryByText(/Invalid Date/i)).not.toBeInTheDocument()
    expect(
      screen.queryByText('giving a lot of information clearly and briefly'),
    ).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Show answer' }))
    expect(screen.getByText('giving a lot of information clearly and briefly')).toBeInTheDocument()
    expect(screen.queryByText('""')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Again/i }))

    expect(await screen.findByRole('heading', { name: 'resilient' })).toBeInTheDocument()
    expect(
      screen.getByText('"concise" marked Again - placed at the end of this session to retry.'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Show answer' }))
    expect(screen.getByText('She stayed resilient during the outage.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Good/i }))

    expect(await screen.findByRole('heading', { name: 'concise' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show answer' }))
    await user.click(screen.getByRole('button', { name: /Good/i }))

    expect(await screen.findByRole('heading', { name: 'Session complete' })).toBeInTheDocument()
  })
})
