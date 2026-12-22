import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getErrorMessage } from '../lib/api'
import type { OAuthExchangeRequest, TokenResponse } from '../types/api'

export default function OAuthCallbackPage() {
  const [searchParams] = useSearchParams()
  const { login, clearSessionMessage } = useAuth()
  const navigate = useNavigate()
  const startedRef = useRef(false)
  const mountedRef = useRef(true)
  const [exchangeError, setExchangeError] = useState('')

  const oauthError = searchParams.get('error')
  const code = searchParams.get('code')?.trim() ?? ''

  const initialError = oauthError
    ? `Google sign-in was cancelled or denied (${oauthError}).`
    : !code
      ? 'Missing sign-in verification code. Please try logging in again.'
      : ''

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  useEffect(() => {
    if (initialError || startedRef.current) return
    startedRef.current = true

    const exchange = async (): Promise<void> => {
      try {
        clearSessionMessage()
        const body: OAuthExchangeRequest = { code }
        const data = await apiRequest<TokenResponse>('/auth/google/exchange', {
          method: 'POST',
          json: body,
          skipAuthRefresh: true,
        })
        if (!mountedRef.current) return
        login(data.access_token, data.refresh_token, data.user)
        navigate('/words', { replace: true })
      } catch (err) {
        if (!mountedRef.current) return
        setExchangeError(
          getErrorMessage(err, 'Could not complete Google sign-in. Please try again.'),
        )
      }
    }

    void exchange()
  }, [code, initialError, login, navigate, clearSessionMessage])

  const displayedError = initialError || exchangeError

  if (displayedError) {
    return (
      <div className="mx-auto max-w-md space-y-5 py-8">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-center" role="alert">
          <h1 className="text-lg font-semibold text-red-900">Google sign-in failed</h1>
          <p className="mt-2 text-sm text-red-700">{displayedError}</p>
          <Link
            to="/login"
            className="mt-5 inline-block rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            Back to log in
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-md py-12 text-center" role="status" aria-live="polite">
      <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-blue-700" />
      <h1 className="mt-4 text-lg font-semibold text-slate-950">Completing Google sign-in...</h1>
      <p className="mt-1 text-sm text-slate-600">
        Please wait while we securely verify your account.
      </p>
    </div>
  )
}
