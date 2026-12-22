import json
import logging
import re
import secrets
from typing import Any

import httpx
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.jose import JoseError, jwt
from authlib.oidc.core import CodeIDToken
from joserfc.errors import JoseError as JoserfcError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crud import oauth_account as oauth_crud
from app.crud import user as user_crud
from app.exceptions.auth import (
    DuplicateValueError,
    InvalidCredentialsError,
    NotAuthorizedError,
)
from app.exceptions.common import BadRequestError, ServiceUnavailableError
from app.exceptions.handlers import is_unique_violation
from app.models.user import User
from app.service import auth as auth_service
from app.service import otp as otp_service
from app.service.job import enqueue_login_email, enqueue_welcome_email

logger = logging.getLogger(__name__)

GOOGLE_PROVIDER = "google"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ["https://accounts.google.com", "accounts.google.com"]


def _oauth_state_key(state: str) -> str:
    return f"oauth:state:{state}"


def _oauth_exchange_key(code: str) -> str:
    return f"oauth:exchange:{code}"


def _require_google_config() -> tuple[str, str]:
    client_id = settings.google_client_id
    client_secret = settings.google_client_secret
    if not client_id or not client_secret:
        raise ServiceUnavailableError("Google OAuth is not configured")
    return client_id, client_secret


async def start_google_login() -> str:
    client_id, client_secret = _require_google_config()
    redis = await otp_service.require_redis()

    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(48)

    client = AsyncOAuth2Client(
        client_id=client_id,
        client_secret=client_secret,
        scope="openid email profile",
        redirect_uri=settings.google_redirect_uri,
        code_challenge_method="S256",
    )
    auth_url, state = client.create_authorization_url(
        GOOGLE_AUTH_URL,
        nonce=nonce,
        code_verifier=code_verifier,
    )

    await redis.set(
        _oauth_state_key(state),
        json.dumps({"nonce": nonce, "code_verifier": code_verifier}),
        ex=settings.oauth_state_ttl_seconds,
    )
    return str(auth_url)


def _build_http_client(**kwargs: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(**kwargs)


async def _fetch_google_jwks() -> dict[str, Any]:
    try:
        async with _build_http_client(timeout=10.0) as http_client:
            resp = await http_client.get(GOOGLE_JWKS_URL)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict) or "keys" not in data:
                raise ValueError("invalid JWKS payload")
            return data
    except (httpx.HTTPError, ValueError) as exc:
        raise ServiceUnavailableError("failed to fetch Google public keys") from exc


async def _verify_google_id_token(
    *,
    id_token: str,
    nonce: str,
    client_id: str,
    access_token: str | None = None,
) -> dict[str, Any]:
    jwks = await _fetch_google_jwks()
    claims_params: dict[str, Any] = {
        "nonce": nonce,
        "client_id": client_id,
    }
    if access_token:
        claims_params["access_token"] = access_token

    try:
        claims = jwt.decode(
            id_token,
            jwks,
            claims_cls=CodeIDToken,
            claims_options={
                "iss": {"essential": True, "values": GOOGLE_ISSUERS},
                "aud": {"essential": True, "values": [client_id]},
                "sub": {"essential": True},
            },
            claims_params=claims_params,
        )
        claims.validate()
    except (JoseError, JoserfcError) as exc:
        logger.warning("invalid Google ID token", extra={"error": str(exc)})
        raise InvalidCredentialsError("invalid Google ID token") from exc

    return dict(claims)


async def _generate_unique_username(
    db: AsyncSession,
    *,
    preferred_name: str | None,
    email: str,
) -> str:
    raw_base = (
        preferred_name.strip()
        if preferred_name and preferred_name.strip()
        else email.split("@", 1)[0]
    )
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", raw_base).strip("_").lower()
    if not slug:
        slug = "user"
    base = slug[:40]

    if await user_crud.get_user_by_username(db, username=base) is None:
        return base

    for _ in range(10):
        candidate = f"{base}_{secrets.token_hex(3)}"
        if await user_crud.get_user_by_username(db, username=candidate) is None:
            return candidate

    return f"user_{secrets.token_hex(4)}"


async def _link_verified_local_user(
    db: AsyncSession,
    *,
    existing_user: User,
    sub: str,
) -> User:
    if not existing_user.email_verified:
        raise DuplicateValueError("an unverified local account already uses this email")

    try:
        await oauth_crud.create_oauth_account(
            db,
            user_id=existing_user.id,
            provider=GOOGLE_PROVIDER,
            provider_subject=sub,
        )
    except IntegrityError as exc:
        await db.rollback()
        if is_unique_violation(exc):
            existing_account = await oauth_crud.get_oauth_account(
                db, provider=GOOGLE_PROVIDER, provider_subject=sub
            )
            if existing_account is not None:
                linked = await user_crud.get_user_by_id(
                    db, user_id=existing_account.user_id
                )
                if linked is not None:
                    return linked
            raise DuplicateValueError("OAuth account already linked") from exc
        raise
    return existing_user


async def _find_or_create_google_user(
    db: AsyncSession,
    *,
    sub: str,
    email: str,
    preferred_name: str | None,
) -> tuple[User, bool]:
    existing_account = await oauth_crud.get_oauth_account(
        db, provider=GOOGLE_PROVIDER, provider_subject=sub
    )
    if existing_account is not None:
        linked_user = await user_crud.get_user_by_id(
            db, user_id=existing_account.user_id
        )
        if linked_user is not None:
            return linked_user, False
        raise InvalidCredentialsError("linked user account not found")

    existing_user = await user_crud.get_user_by_email_ci(db, email=email)
    if existing_user is not None:
        linked = await _link_verified_local_user(
            db, existing_user=existing_user, sub=sub
        )
        return linked, False

    for _ in range(5):
        username = await _generate_unique_username(
            db, preferred_name=preferred_name, email=email
        )
        try:
            created = await user_crud.create_user(
                db,
                username=username,
                role="user",
                email=email,
                phone=None,
                password_hash=None,
                email_verified=True,
                phone_verified=False,
                commit=False,
            )
            await oauth_crud.create_oauth_account(
                db,
                user_id=created.id,
                provider=GOOGLE_PROVIDER,
                provider_subject=sub,
                commit=False,
            )
            await db.commit()
            await db.refresh(created)
            return created, True
        except IntegrityError as exc:
            await db.rollback()
            if not is_unique_violation(exc):
                raise

            raced_account = await oauth_crud.get_oauth_account(
                db, provider=GOOGLE_PROVIDER, provider_subject=sub
            )
            if raced_account is not None:
                raced_user = await user_crud.get_user_by_id(
                    db, user_id=raced_account.user_id
                )
                if raced_user is not None:
                    return raced_user, False

            raced_email_user = await user_crud.get_user_by_email_ci(db, email=email)
            if raced_email_user is not None:
                linked = await _link_verified_local_user(
                    db, existing_user=raced_email_user, sub=sub
                )
                return linked, False

    raise DuplicateValueError("failed to allocate unique username for OAuth user")


async def handle_google_callback(
    db: AsyncSession,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
) -> str:
    client_id, client_secret = _require_google_config()

    if error:
        raise InvalidCredentialsError(f"Google OAuth rejected: {error}")

    if not code or not state:
        raise BadRequestError("missing OAuth code or state")

    redis = await otp_service.require_redis()
    state_key = _oauth_state_key(state)
    if hasattr(redis, "getdel"):
        raw_state = await redis.getdel(state_key)
    else:
        raw_state = await redis.get(state_key)
        if raw_state is not None:
            await redis.delete(state_key)

    if raw_state is None:
        raise BadRequestError("invalid or expired OAuth state")

    saved_state = json.loads(raw_state)
    nonce = str(saved_state["nonce"])
    code_verifier = str(saved_state["code_verifier"])

    try:
        async with AsyncOAuth2Client(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=settings.google_redirect_uri,
        ) as client:
            token = await client.fetch_token(
                GOOGLE_TOKEN_URL,
                code=code,
                redirect_uri=settings.google_redirect_uri,
                code_verifier=code_verifier,
            )
    except AuthlibBaseError as exc:
        logger.warning("Google OAuth token exchange failed", extra={"error": str(exc)})
        raise InvalidCredentialsError(
            "failed to exchange Google authorization code"
        ) from exc
    except httpx.RequestError as exc:
        raise ServiceUnavailableError(
            "Google OAuth token endpoint unavailable"
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning(
            "Google OAuth token endpoint HTTP error", extra={"error": str(exc)}
        )
        raise InvalidCredentialsError(
            "failed to exchange Google authorization code"
        ) from exc

    id_token = token.get("id_token")
    if not isinstance(id_token, str) or not id_token:
        raise InvalidCredentialsError("Google response missing id_token")

    access_token = token.get("access_token")
    claims = await _verify_google_id_token(
        id_token=id_token,
        nonce=nonce,
        client_id=client_id,
        access_token=access_token if isinstance(access_token, str) else None,
    )

    sub = claims.get("sub")
    email = claims.get("email")
    email_verified = claims.get("email_verified")
    name = claims.get("name")

    if not isinstance(sub, str) or not sub or not isinstance(email, str) or not email:
        raise InvalidCredentialsError(
            "Google ID token missing required identity claims"
        )

    if email_verified is not True:
        raise NotAuthorizedError("Google email address is not verified")

    target_user, is_new = await _find_or_create_google_user(
        db,
        sub=sub,
        email=email,
        preferred_name=name if isinstance(name, str) else None,
    )

    exchange_code = secrets.token_urlsafe(32)
    await redis.set(
        _oauth_exchange_key(exchange_code),
        json.dumps({"user_id": target_user.id, "is_new": is_new}),
        ex=settings.oauth_exchange_code_ttl_seconds,
    )

    logger.info(
        "google oauth login completed",
        extra={"user_id": target_user.id, "is_new": is_new},
    )

    base_frontend = settings.frontend_url.rstrip("/")
    return f"{base_frontend}/auth/callback?code={exchange_code}"


async def exchange_google_code(db: AsyncSession, code: str) -> dict:
    redis = await otp_service.require_redis()
    exchange_key = _oauth_exchange_key(code)

    if hasattr(redis, "getdel"):
        raw = await redis.getdel(exchange_key)
    else:
        raw = await redis.get(exchange_key)
        if raw is not None:
            await redis.delete(exchange_key)

    if raw is None:
        raise InvalidCredentialsError("invalid or expired OAuth exchange code")

    data = json.loads(raw)
    user_id = int(data["user_id"])
    is_new = bool(data.get("is_new", False))

    target_user = await user_crud.get_user_by_id(db, user_id=user_id)
    if target_user is None:
        raise InvalidCredentialsError("user not found")

    if is_new:
        await enqueue_welcome_email(
            db,
            user_id=target_user.id,
            email=target_user.email,
            username=target_user.username,
        )
    else:
        await enqueue_login_email(
            db,
            user_id=target_user.id,
            email=target_user.email,
            username=target_user.username,
        )

    return await auth_service.issue_tokens(db, target_user)
