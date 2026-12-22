import { useEffect, useState, type FormEvent } from 'react'
import { useCountdown } from '../hooks/useCountdown'
import { apiRequest, getErrorMessage } from '../lib/api'
import { validateOtpCode, validatePhone } from '../lib/format'
import type {
  OtpSentResponse,
  PhoneSendOtpRequest,
  PhoneVerifyRequest,
  UserResponse,
} from '../types/api'

interface VerifyPhoneModalProps {
  initialPhone: string
  onClose: () => void
  onVerified: (updatedUser: UserResponse) => void
}

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 focus:outline-none aria-[invalid=true]:border-red-500'

export default function VerifyPhoneModal({
  initialPhone,
  onClose,
  onVerified,
}: VerifyPhoneModalProps) {
  const [step, setStep] = useState<'phone' | 'code'>('phone')
  const [phone, setPhone] = useState(initialPhone)
  const [code, setCode] = useState('')
  const [fieldError, setFieldError] = useState('')
  const [serverError, setServerError] = useState('')
  const [infoMessage, setInfoMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [resending, setResending] = useState(false)
  const resendCountdown = useCountdown(0)

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  const sendOtp = async (phoneNumber: string): Promise<void> => {
    const body: PhoneSendOtpRequest = { phone: phoneNumber }
    const data = await apiRequest<OtpSentResponse>('/users/me/phone/send-otp', {
      method: 'POST',
      json: body,
    })
    setInfoMessage(data.message || `Verification code sent for ${phoneNumber}.`)
    resendCountdown.start(data.resend_after)
  }

  const handleSendOtp = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const trimmed = phone.trim()
    if (!trimmed) {
      setFieldError('Phone number is required.')
      return
    }
    const phoneErr = validatePhone(trimmed)
    if (phoneErr) {
      setFieldError(phoneErr)
      return
    }

    setFieldError('')
    setServerError('')
    setInfoMessage('')
    setSubmitting(true)
    try {
      await sendOtp(trimmed)
      setCode('')
      setStep('code')
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not send verification code.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleVerify = async (e: FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault()
    const codeErr = validateOtpCode(code)
    if (codeErr) {
      setFieldError(codeErr)
      return
    }

    setFieldError('')
    setServerError('')
    setSubmitting(true)
    try {
      const body: PhoneVerifyRequest = { code: code.trim() }
      const updated = await apiRequest<UserResponse>('/users/me/phone/verify', {
        method: 'POST',
        json: body,
      })
      onVerified(updated)
    } catch (err) {
      setServerError(getErrorMessage(err, 'Invalid or expired verification code.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleResend = async (): Promise<void> => {
    if (resendCountdown.secondsLeft > 0 || resending) return
    setServerError('')
    setInfoMessage('')
    setResending(true)
    try {
      await sendOtp(phone.trim())
    } catch (err) {
      setServerError(getErrorMessage(err, 'Could not resend verification code.'))
    } finally {
      setResending(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="verify-phone-modal-title"
        className="w-full max-w-md space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-lg"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="verify-phone-modal-title" className="text-lg font-semibold text-slate-950">
              Verify phone number
            </h2>
            <p className="mt-0.5 text-sm text-slate-600">
              {step === 'phone'
                ? 'Receive a 6-digit SMS code to verify your optional mobile number.'
                : `Enter the 6-digit code sent for ${phone.trim()}.`}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close verify phone dialog"
            className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            Close
          </button>
        </div>

        {infoMessage && (
          <div
            className="rounded-lg border border-blue-200 bg-blue-50 px-3.5 py-2.5 text-sm text-blue-900"
            role="status"
          >
            {infoMessage}
          </div>
        )}

        {serverError && (
          <div
            className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700"
            role="alert"
          >
            {serverError}
          </div>
        )}

        {step === 'phone' ? (
          <form onSubmit={handleSendOtp} noValidate className="space-y-4">
            <div>
              <label
                htmlFor="verify-phone-input"
                className="mb-1.5 block text-sm font-medium text-slate-800"
              >
                Mobile number
              </label>
              <input
                id="verify-phone-input"
                type="tel"
                autoComplete="tel"
                value={phone}
                onChange={(e) => {
                  setPhone(e.target.value)
                  if (fieldError) setFieldError('')
                }}
                placeholder="09123456789"
                aria-invalid={Boolean(fieldError)}
                aria-describedby={fieldError ? 'verify-phone-error' : 'verify-phone-hint'}
                className={inputClass}
              />
              {fieldError ? (
                <p id="verify-phone-error" className="mt-1 text-xs text-red-600">
                  {fieldError}
                </p>
              ) : (
                <p id="verify-phone-hint" className="mt-1 text-xs text-slate-500">
                  Iranian mobile format: 09xxxxxxxxx.
                </p>
              )}
            </div>

            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-60"
              >
                {submitting ? 'Sending...' : 'Send SMS code'}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleVerify} noValidate className="space-y-4">
            <div>
              <label
                htmlFor="verify-phone-otp"
                className="mb-1.5 block text-sm font-medium text-slate-800"
              >
                SMS verification code
              </label>
              <input
                id="verify-phone-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                placeholder="123456"
                value={code}
                onChange={(e) => {
                  setCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                  if (fieldError) setFieldError('')
                }}
                aria-invalid={Boolean(fieldError)}
                aria-describedby={fieldError ? 'verify-phone-otp-error' : undefined}
                className={`${inputClass} font-mono tracking-widest`}
              />
              {fieldError && (
                <p id="verify-phone-otp-error" className="mt-1 text-xs text-red-600">
                  {fieldError}
                </p>
              )}
            </div>

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => void handleResend()}
                disabled={resendCountdown.secondsLeft > 0 || resending}
                className="font-medium text-blue-700 hover:underline disabled:cursor-not-allowed disabled:text-slate-400 disabled:no-underline"
              >
                {resending
                  ? 'Sending...'
                  : resendCountdown.secondsLeft > 0
                    ? `Resend code in ${resendCountdown.secondsLeft}s`
                    : 'Resend code'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setStep('phone')
                  setCode('')
                  setFieldError('')
                  setServerError('')
                  setInfoMessage('')
                  resendCountdown.reset()
                }}
                className="font-medium text-slate-600 hover:text-slate-950 hover:underline"
              >
                Change number
              </button>
            </div>

            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-60"
              >
                {submitting ? 'Verifying...' : 'Verify phone'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
