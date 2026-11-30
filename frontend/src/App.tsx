import { Route, BrowserRouter as Router, Routes } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import Navbar from './components/Navbar'
import ProtectedRoute from './components/ProtectedRoute'
import { AuthProvider } from './context/AuthContext'
import AdminPage from './pages/AdminPage'
import EditWordPage from './pages/EditWordPage'
import HomePage from './pages/HomePage'
import LoginPage from './pages/LoginPage'
import ProfilePage from './pages/ProfilePage'
import ReviewPage from './pages/ReviewPage'
import SignupPage from './pages/SignupPage'
import WordsPage from './pages/WordsPage'

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <Router>
          <Navbar />
          <main className="mx-auto max-w-4xl px-6 py-8">
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/signup" element={<SignupPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route
                path="/words"
                element={
                  <ProtectedRoute>
                    <WordsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/words/:id/edit"
                element={
                  <ProtectedRoute>
                    <EditWordPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/words/:id/reviews"
                element={
                  <ProtectedRoute>
                    <EditWordPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/review"
                element={
                  <ProtectedRoute>
                    <ReviewPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <ProfilePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <ProtectedRoute>
                    <AdminPage />
                  </ProtectedRoute>
                }
              />
            </Routes>
          </main>
        </Router>
      </AuthProvider>
    </ErrorBoundary>
  )
}
