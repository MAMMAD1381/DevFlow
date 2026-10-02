"""Tests for request-scoped middleware."""

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.middleware import PROBE_PATHS, _is_probe_path


def test_probe_paths_match_registered_routes() -> None:
    """Regression guard: the exemption must name the real probe URLs.

    This was wrong once already -- the middleware exempted "/health" while the
    route was actually "/api/v1/health" -- and nothing caught it, because no
    test compared the constant against the router table.

    If a probe path is ever renamed, this fails instead of silently breaking
    container healthchecks in production.
    """
    from app.main import app

    # Read the OpenAPI schema rather than app.routes: FastAPI keeps included
    # routers lazily, so route objects are not individually addressable.
    registered = {
        path for path in app.openapi()["paths"] if path.startswith("/api/v1/health")
    }

    assert registered == PROBE_PATHS
    # The old, incorrect value must not come back.
    assert "/health" not in PROBE_PATHS


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api/v1/health", True),
        ("/api/v1/health/ready", True),
        ("/health", False),
        ("/api/v1/users/me", False),
        ("/api/v1/auth/login", False),
    ],
)
def test_is_probe_path(path: str, expected: bool) -> None:
    assert _is_probe_path(path) is expected


async def test_https_redirect_is_inactive_in_development(
    client: AsyncClient,
) -> None:
    """Outside production, plain HTTP is fine and nothing is redirected."""
    assert settings.is_production is False

    response = await client.get("/api/v1/health")

    assert response.status_code == 200


async def test_probes_are_not_redirected_in_production(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A healthcheck that gets a 307 fails the container health probe."""
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))

    for path in PROBE_PATHS:
        response = await client.get(
            path,
            headers={"x-forwarded-proto": "http"},
            follow_redirects=False,
        )
        assert response.status_code == 200, f"{path} was redirected"


async def test_normal_routes_are_redirected_in_production(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Everything else must be forced onto HTTPS."""
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))

    response = await client.get(
        "/api/v1/users/me",
        headers={"x-forwarded-proto": "http"},
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert response.headers["location"].startswith("https://")


async def test_https_requests_pass_through_in_production(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Already-encrypted traffic must not be redirected again."""
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))

    response = await client.get(
        "/api/v1/health",
        headers={"x-forwarded-proto": "https"},
        follow_redirects=False,
    )

    assert response.status_code == 200
