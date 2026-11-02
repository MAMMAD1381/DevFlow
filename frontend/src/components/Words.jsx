import { useState, useEffect } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { apiRequest } from '../api'
import { useAuth } from '../AuthContext'

const PAGE_SIZE = 20

export default function Words() {
  const { token } = useAuth()
  const [words, setWords] = useState([])
  const [newWord, setNewWord] = useState({ word: '', meaning: '', example_sentence: '' })
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    loadWords(0)
  }, [token, navigate])

  const loadWords = async (newOffset = 0) => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (search) params.set('q', search)
      params.set('offset', String(newOffset))
      params.set('limit', String(PAGE_SIZE))
      const res = await apiRequest(`/words?${params.toString()}`)
      const data = await res.json()
      const items = data.items || data
      setWords(items)
      setTotal(data.total ?? items.length)
      setOffset(newOffset)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const handleChange = (e) => {
    setNewWord({ ...newWord, [e.target.name]: e.target.value })
  }

  const handleCreateWord = async (e) => {
    e.preventDefault()
    try {
      const res = await apiRequest('/words', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          word: newWord.word,
          meaning: newWord.meaning,
          example_sentence: newWord.example_sentence || null,
        }),
      })
      if (res.ok) {
        setNewWord({ word: '', meaning: '', example_sentence: '' })
        await loadWords()
      } else {
        const err = await res.json()
        setError(err.detail || 'Failed to create word')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  const deleteWord = async (id) => {
    if (!confirm('Delete this word?')) return
    try {
      const res = await apiRequest(`/words/${id}`, { method: 'DELETE' })
      if (res.ok) await loadWords(offset)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h2>My Vocabulary</h2>
      <form onSubmit={(e) => { e.preventDefault(); loadWords(0) }} style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search words..."
          style={{ flex: 1, padding: '0.6rem', border: '1px solid #d1d5db', borderRadius: '6px' }}
        />
        <button type="submit" style={{ padding: '0.6rem 1rem' }}>Search</button>
        <button type="button" onClick={() => loadWords(offset)} style={{ padding: '0.6rem 1rem' }}>Refresh</button>
      </form>
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      {loading ? (
        <p style={{ textAlign: 'center', color: '#6b7280', padding: '2rem' }}>Loading...</p>
      ) : words.length > 0 ? (
        <>
        <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: '2rem' }}>
          <thead>
            <tr>
              <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Word</th>
              <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Meaning</th>
              <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Example</th>
              <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {words.map((w) => (
              <tr key={w.id}>
                <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}><strong>{w.word}</strong></td>
                <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{w.meaning}</td>
                <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{w.example_sentence}</td>
                <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>
                  <Link to={`/words/${w.id}/edit`} style={{ marginRight: '0.5rem' }}>Edit</Link>
                  <Link to={`/words/${w.id}/reviews`} style={{ marginRight: '0.5rem' }}>History</Link>
                  <button onClick={() => deleteWord(w.id)} style={{ color: '#dc2626', background: 'none', border: 'none', cursor: 'pointer' }}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
          <span style={{ color: '#6b7280' }}>Total: {total} | Page {Math.floor(offset / PAGE_SIZE) + 1} of {Math.max(1, Math.ceil(total / PAGE_SIZE))}</span>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button disabled={offset <= 0} onClick={() => loadWords(Math.max(0, offset - PAGE_SIZE))}>Prev</button>
            <button disabled={offset + PAGE_SIZE >= total} onClick={() => loadWords(offset + PAGE_SIZE)}>Next</button>
          </div>
        </div>
        </>
      ) : (
        <p style={{ textAlign: 'center', color: '#6b7280', padding: '2rem' }}>No words yet. Add your first word below.</p>
      )}
      <h3 style={{ marginTop: '2rem' }}>Add New Word</h3>
      <form onSubmit={handleCreateWord} style={{ background: '#f9fafb', padding: '1.5rem', borderRadius: '8px', border: '1px solid #e5e7eb' }}>
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Word</label>
        <input name="word" value={newWord.word} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Meaning</label>
        <input name="meaning" value={newWord.meaning} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Example Sentence (optional)</label>
        <input name="example_sentence" value={newWord.example_sentence} onChange={handleChange} style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <button type="submit" style={{ padding: '0.6rem 1.2rem', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Add Word</button>
      </form>
    </div>
  )
}

function normalizeError(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
  if (typeof detail === 'object' && detail !== null) return JSON.stringify(detail)
  return detail
}
