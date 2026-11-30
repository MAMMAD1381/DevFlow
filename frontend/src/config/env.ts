export interface RuntimeEnv {
  apiBase: string
  wsUrl: string
  sentryDsn: string
  environment: string
}

declare global {
  interface Window {
    __DEVFLOW_ENV__?: Partial<{
      VITE_API_BASE: string
      VITE_WS_URL: string
      VITE_SENTRY_DSN: string
      VITE_ENVIRONMENT: string
    }>
  }
}

function readVar(
  key: 'VITE_API_BASE' | 'VITE_WS_URL' | 'VITE_SENTRY_DSN' | 'VITE_ENVIRONMENT',
): string {
  const runtimeVal = window.__DEVFLOW_ENV__?.[key]
  if (typeof runtimeVal === 'string' && runtimeVal.trim() !== '') {
    return runtimeVal.trim()
  }
  const buildVal = import.meta.env[key]
  if (typeof buildVal === 'string' && buildVal.trim() !== '') {
    return buildVal.trim()
  }
  return ''
}

export const runtimeEnv: RuntimeEnv = {
  apiBase: readVar('VITE_API_BASE').replace(/\/+$/, ''),
  wsUrl: readVar('VITE_WS_URL').replace(/\/+$/, ''),
  sentryDsn: readVar('VITE_SENTRY_DSN'),
  environment: readVar('VITE_ENVIRONMENT') || import.meta.env.MODE || 'development',
}
