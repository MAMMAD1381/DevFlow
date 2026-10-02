"""Authentication-specific errors."""

from app.exceptions.base import AuthenticationError


class InvalidCredentialsError(AuthenticationError):
    """Wrong email or password.

    Deliberately does not distinguish which one was wrong, so the response
    cannot be used to enumerate registered accounts.
    """

    code = "invalid_credentials"
    detail = "Invalid email or password."


class InvalidTokenError(AuthenticationError):
    """Token missing, malformed, expired, or signed with the wrong key."""

    code = "invalid_token"
    detail = "Could not validate credentials."


class ExpiredTokenError(InvalidTokenError):
    code = "token_expired"
    detail = "The token has expired."


class RevokedTokenError(InvalidTokenError):
    code = "token_revoked"
    detail = "The token has been revoked."


class InactiveUserError(AuthenticationError):
    code = "inactive_user"
    detail = "This account is inactive."
