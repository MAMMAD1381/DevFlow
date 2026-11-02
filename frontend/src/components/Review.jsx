import { useState, useEffect } from 'react'
import { apiRequest } from '../api'
import { useAuth } from '../AuthContext'

export default function Review() {
  const { token, logout } = useAuth()
  const [dueWords, setDueWords] = useState([])
  const [selectedRating, setSelectedRating] = useState({})
  const [error, setError] = useState('')

  useEffect(() => {
    if (!token) {
      window.location.pathname = '/login'
      return
    }
    loadDueWords()
  }, [token])

  const loadDueWords = async () => {
    try {
      const res = await apiRequest('/words/due')
      const data = await res.json()
      setDueWords(data.items || data)
    } catch (e) {
      setError(e.message)
    }
  }

  const setRating = (id, rating) => {
    setSelectedRating({ ...selectedRating, [id]: rating })
  }

  const submitReview = async (id) => {
    const rating = selectedRating[id]
    if (!rating) return
    try {
      const res = await apiRequest(`/words/${id}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rating }),
      })
      if (res.ok) {
        const next = { ...selectedRating }
        delete next[id]
        setSelectedRating(next)
        await loadDueWords()
      } else {
        const err = await res.json()
        setError(normalizeError(err.detail) || 'Failed to submit review')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h2>Words Due for Review</h2>
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      {dueWords.length === 0 ? (
        <p style={{ textAlign: 'center', color: '#6b7280', padding: '2rem' }}>No words due for review. Check back later!</p>
      ) : (
        dueWords.map((w) => (
          <div key={w.id} style={{ border: '1px solid #e5e7eb', borderRadius: '8px', padding: '1rem', marginBottom: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '0.5rem' }}>
              <strong>{w.word}</strong>
              <span style={{ fontSize: '0.8rem', background: '#fef3c7', color: '#92400e', padding: '0.2rem 0.6rem', borderRadius: '999px' }}>{new Date(w.next_review_at).toLocaleDateString()}</span>
            </div>
            <p>{w.meaning}</p>
            <p><em>"{w.example_sentence}"</em></p>
            <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.5rem' }}>
              {['again', 'good', 'easy'].map((r) => (
                <button
                  key={r}
                  onClick={() => setRating(w.id, r)}
                  style={{
                    flex: 1,
                    padding: '0.5rem',
                    background: selectedRating[w.id] === r ? '#3b82f6' : '#f3f4f6',
                    color: selectedRating[w.id] === r ? '#fff' : '#374151',
                    border: `1px solid ${selectedRating[w.id] === r ? '#3b82f6' : '#d1d5db'}`,
                    cursor: 'pointer',
                  }}
                >
                  {r}
                </button>
              ))}
            </div>
            {selectedRating[w.id] && (
              <button onClick={() => submitReview(w.id)} style={{ padding: '0.5rem 1rem', background: '#6b7280', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>
                Submit Review
              </button>
            )}
          </div>
        ))
      )}
    </div>
  )
}

function normalizeError(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
  if (typeof detail === 'object' && detail !== null) return JSON.stringify(detail)
  return detail
}
