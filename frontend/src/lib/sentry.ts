import * as Sentry from '@sentry/react'
import { runtimeEnv } from '../config/env'

export function initSentry(): void {
  if (!runtimeEnv.sentryDsn) {
    return
  }

  Sentry.init({
    dsn: runtimeEnv.sentryDsn,
    environment: runtimeEnv.environment,
    tracesSampleRate: 0.1,
    sendDefaultPii: false,
    beforeSend(event) {
      if (event.request?.headers) {
        const headers = { ...event.request.headers }
        delete headers.Authorization
        delete headers.authorization
        delete headers.Cookie
        delete headers.cookie
        event.request.headers = headers
      }
      return event
    },
  })
}

export { Sentry }
