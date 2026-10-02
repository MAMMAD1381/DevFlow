"""Health probe tests and OpenAPI contract checks."""

from fastapi.security import HTTPBearer

from app.main import app
from app.security.scheme import bearer_scheme


async def test_health_reports_ok(client) -> None:
    """A liveness probe must not depend on the database."""
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_checks_the_database(client) -> None:
    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


async def test_root_advertises_the_docs(client) -> None:
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json()["health"] == "/api/v1/health"


def test_security_scheme_is_a_plain_bearer_token() -> None:
    """Regression guard for the Swagger Authorize dialog.

    OAuth2PasswordBearer makes Swagger render username, password, client_id,
    and client_secret fields -- none of which this API accepts, since login is
    a JSON POST with an email and password. HTTPBearer advertises
    ``http``/``bearer``, so the dialog asks for one token and nothing else.
    """
    assert isinstance(bearer_scheme, HTTPBearer)

    scheme = app.openapi()["components"]["securitySchemes"]["BearerAuth"]
    assert scheme["type"] == "http"
    assert scheme["scheme"] == "bearer"


def test_protected_routes_reference_the_bearer_scheme() -> None:
    """Secured endpoints must point at the named scheme, not oauth2."""
    schema = app.openapi()

    assert schema["paths"]["/api/v1/users/me"]["get"]["security"] == [
        {"BearerAuth": []}
    ]
    assert schema["paths"]["/api/v1/auth/logout-all"]["post"]["security"] == [
        {"BearerAuth": []}
    ]
    # Public endpoints must stay unauthenticated in the docs.
    assert "security" not in schema["paths"]["/api/v1/auth/login"]["post"]
