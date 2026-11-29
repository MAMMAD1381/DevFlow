# ADR-001: Browser Token Storage (`localStorage` vs `httpOnly` Cookies)

- **Status:** Accepted (revisit before multi-tenant / sensitive-data expansion or third-party script integration)
- **Context:** DevFlow serves a React SPA and a FastAPI API (`/api/v1/auth/login`, `/api/v1/auth/signup`, `/api/v1/auth/refresh`, `/api/v1/auth/logout`) plus a WebSocket notification stream (`/ws/notifications`).

## Options Evaluated

### 1. `localStorage` + Bearer `Authorization` Header (Current)
- **How it works:** FastAPI returns `{ access_token, refresh_token }` JSON. The SPA stores both in `localStorage` and sends `Authorization: Bearer <access_token>` on REST calls and `{ type: "auth", token }` as the first WebSocket frame.
- **Pros:**
  - Simple stateless API client that works identically across origins (dev Vite server on `:5173`, Docker Compose Nginx on `:80`, future mobile/CLI clients).
  - Immune to CSRF because browsers do not auto-attach `Authorization` headers on cross-site form submits or image/fetch requests.
- **Cons:**
  - Any successful XSS payload (or malicious browser extension) can read `localStorage` and exfiltrate both tokens.

### 2. `httpOnly` `SameSite=Lax` Cookies + CSRF Protection
- **How it works:** FastAPI sets `access_token` and `refresh_token` in `HttpOnly; Secure; SameSite=Lax` cookies; state-changing endpoints validate a double-submit `X-CSRF-Token` header or `Origin` check.
- **Pros:**
  - JavaScript cannot directly read the cookies (`document.cookie` hides `HttpOnly`), preventing silent token exfiltration via read-only XSS.
- **Cons:**
  - Still vulnerable to authenticated actions **while the victim's tab is open** if XSS exists (an attacker script can just issue `fetch()` calls using the browser's implicit cookie jar).
  - Requires CSRF token plumbing on every mutating request (`POST`/`PATCH`/`DELETE`), cookie domain/path management, and a dedicated cookie/ticket flow for WebSocket connections and non-browser API clients.

### 3. Hybrid (Recommended Migration Target Later)
- Store only the **refresh token** in an `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth/refresh` cookie, and keep the short-lived **access token** strictly in JavaScript memory (never `localStorage`).
- **Why this is the strongest future upgrade:** Refresh rotation happens solely via `/api/v1/auth/refresh` (small CSRF surface), while closing a tab wipes the in-memory access token.

## Threat Model & Current Mitigations

Under the current `localStorage` design, our primary threat is **XSS**:

1. **Strict Content Security Policy (`SecurityHeadersMiddleware` + `nginx/nginx.conf`):**
   - `script-src 'self'` blocks inline `<script>` tags and external script hosts.
   - `frame-ancestors 'none'` and `X-Frame-Options: DENY` block clickjacking.
2. **React auto-escaping:** No unescaped `dangerouslySetInnerHTML` sinks are used in the SPA.
3. **Short-lived access tokens & rotating refresh tokens:**
   - Access tokens expire in `15` minutes (`ACCESS_TOKEN_EXPIRE_MINUTES=15`).
   - Refresh tokens rotate atomically per use (`jti` tracking in PostgreSQL) and support explicit `/api/v1/auth/logout` revocation and full-session revocation on password change.
4. **WebSocket URL hygiene:** The access token is sent in the first WebSocket JSON frame instead of `?token=...`, keeping tokens out of Nginx/Uvicorn access logs and browser history.

## Decision

Keep `localStorage` for Phase 7 so browser clients, local dev ports, and automated API tests share a single Bearer-token contract without adding CSRF state complexity prematurely.

## Triggers to Migrate to Option 3 (Hybrid)

Migrate to an `HttpOnly` refresh cookie + in-memory access token if any of the following happen:
1. DevFlow introduces third-party analytics, embeds, or user-authored rich HTML/Markdown that expands the XSS attack surface.
2. DevFlow stores higher-sensitivity personal, billing, or multi-tenant organization data.
3. Access token lifetimes need to remain short without forcing re-login when tabs do not share `localStorage`.