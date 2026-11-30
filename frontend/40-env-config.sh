#!/bin/sh
set -eu

escape_js() {
  printf '%s' "${1:-}" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

cat <<EOF > /usr/share/nginx/html/env-config.js
window.__DEVFLOW_ENV__ = {
  VITE_API_BASE: "$(escape_js "${VITE_API_BASE:-}")",
  VITE_WS_URL: "$(escape_js "${VITE_WS_URL:-}")",
  VITE_SENTRY_DSN: "$(escape_js "${VITE_SENTRY_DSN:-}")",
  VITE_ENVIRONMENT: "$(escape_js "${VITE_ENVIRONMENT:-development}")"
};
EOF
