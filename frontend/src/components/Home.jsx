import { useNavigate, Link } from 'react-router-dom'
import { getAuthToken } from '../api'

export default function Home() {
  const navigate = useNavigate()
  const token = getAuthToken()

  return (
    <div>
      <h2>Welcome to DevFlow</h2>
      {!token ? (
        <>
          <p>Please <Link to="/signup">signup</Link> or <Link to="/login">login</Link> to start learning.</p>
        </>
      ) : (
        <>
          <p>You're logged in. Go to <Link to="/words">Words</Link> to manage your vocabulary.</p>
          <button
            onClick={() => navigate('/words')}
            style={{ padding: '0.6rem 1.2rem', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}
          >
            Go to Words
          </button>
        </>
      )}
    </div>
  )
}
