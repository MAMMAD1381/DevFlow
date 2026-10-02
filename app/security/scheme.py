"""Bearer-token security scheme.

Deliberately ``HTTPBearer`` rather than ``OAuth2PasswordBearer``:

This API is not an OAuth2 authorization server. There is no client_id, no
client_secret, and no token exchange grant -- you POST your email and
password to ``/api/v1/auth/login`` as JSON and receive a token. Advertising
the OAuth2 password flow makes Swagger render a client-credentials form with
fields this API does not implement, which is simply wrong documentation.

``HTTPBearer`` describes what actually happens (Authorization: Bearer <jwt>)
so the Authorize dialog asks for the token and nothing else.
"""

from fastapi.security import HTTPBearer

# auto_error=False lets us raise our own InvalidTokenError so every 401 uses
# the same error envelope, instead of FastAPI's bare HTTPException.
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="Paste the `access_token` returned by `/api/v1/auth/login`.",
)
