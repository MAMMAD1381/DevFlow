import { useState, useEffect } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { apiRequest } from '../api'
import { useAuth } from '../AuthContext'

export default function EditWord() {
  const { token, logout } = useAuth()
  const { id } = useParams()
  const navigate = useNavigate()
  const [word, setWord] = useState({ id: '', word: '', meaning: '', example_sentence: '' })
  const [error, setError] = useState('')

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    loadWord()
  }, [token, navigate, id])

  const loadWord = async () => {
    try {
      const res = await apiRequest(`/words/${id}`)
      const data = await res.json()
      setWord(data)
    } catch (e) {
      setError(e.message)
    }
  }

  const handleChange = (e) => {
    setWord({ ...word, [e.target.name]: e.target.value })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    try {
      const res = await apiRequest(`/words/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          word: word.word,
          meaning: word.meaning,
          example_sentence: word.example_sentence,
        }),
      })
      if (res.ok) {
        navigate('/words')
      } else {
        setError('Failed to update word')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h2>Edit Word</h2>
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      <form onSubmit={handleSubmit} style={{ background: '#f9fafb', padding: '1.5rem', borderRadius: '8px', border: '1px solid #e5e7eb' }}>
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Word</label>
        <input name="word" value={word.word} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Meaning</label>
        <input name="meaning" value={word.meaning} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Example Sentence</label>
        <input name="example_sentence" value={word.example_sentence} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <button type="submit" style={{ padding: '0.6rem 1.2rem', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Save Changes</button>
        <Link to="/words" style={{ marginLeft: '0.5rem', textDecoration: 'none', color: '#6b7280' }}>Cancel</Link>
      </form>
    </div>
  )
}
