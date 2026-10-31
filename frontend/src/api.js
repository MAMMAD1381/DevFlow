const API_BASE = 'http://localhost:8000'

function getToken() {
  return localStorage.getItem('token')
}

function authHeaders() {
  const token = getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export async function apiRequest(path, options = {}) {
  const res = await fetch(API_BASE + path, {
    ...options,
    headers: { ...authHeaders(), ...options.headers },
  })

  if (res.status === 401) {
    localStorage.removeItem('token')
    window.location.pathname = '/login'
    throw new Error('Session expired')
  }

  return res
}

export function getAuthToken() {
  return localStorage.getItem('token')
}

export function setAuthToken(token) {
  localStorage.setItem('token', token)
}

export function clearAuthToken() {
  localStorage.removeItem('token')
}
