import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'

export default function HomePage() {
  const navigate = useNavigate()
  const { token } = useAuth()

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold text-slate-900">Welcome to DevFlow</h2>
      {!token ? (
        <p className="text-slate-600">
          Please{' '}
          <Link to="/signup" className="text-blue-600 underline hover:text-blue-700">
            signup
          </Link>{' '}
          or{' '}
          <Link to="/login" className="text-blue-600 underline hover:text-blue-700">
            login
          </Link>{' '}
          to start learning.
        </p>
      ) : (
        <div className="space-y-4">
          <p className="text-slate-600">
            You&apos;re logged in. Go to{' '}
            <Link to="/words" className="text-blue-600 underline hover:text-blue-700">
              Words
            </Link>{' '}
            to manage your vocabulary.
          </p>
          <button
            type="button"
            onClick={() => navigate('/words')}
            className="rounded-lg bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700"
          >
            Go to Words
          </button>
        </div>
      )}
    </div>
  )
}
