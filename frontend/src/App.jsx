import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import { AuthProvider } from './AuthContext'
import Navbar from './components/Navbar'
import Home from './components/Home'
import Signup from './components/Signup'
import Login from './components/Login'
import Words from './components/Words'
import EditWord from './components/EditWord'
import Review from './components/Review'
import Profile from './components/Profile'
import Admin from './components/Admin'
import ProtectedRoute from './components/ProtectedRoute'

function App() {
  return (
    <AuthProvider>
      <Router>
        <Navbar />
        <main style={{ padding: '2rem', maxWidth: '800px', margin: '0 auto' }}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/signup" element={<Signup />} />
            <Route path="/login" element={<Login />} />
            <Route path="/words" element={<ProtectedRoute><Words /></ProtectedRoute>} />
            <Route path="/words/:id/edit" element={<ProtectedRoute><EditWord /></ProtectedRoute>} />
            <Route path="/words/:id/reviews" element={<ProtectedRoute><EditWord /></ProtectedRoute>} />
            <Route path="/review" element={<ProtectedRoute><Review /></ProtectedRoute>} />
            <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
            <Route path="/admin" element={<ProtectedRoute><Admin /></ProtectedRoute>} />
          </Routes>
        </main>
      </Router>
    </AuthProvider>
  )
}

export default App
