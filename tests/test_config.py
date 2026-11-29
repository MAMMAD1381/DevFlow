import pytest
from pydantic import ValidationError

from app.config import Settings, find_secret_issues

_STRONG_SECRET = "xK9#mP2$vL8@nQ4!rT7^wZ1&yB5*cD3("
_STRONG_HEALTH = "aF4$gH7*jK9!mN2@pQ5^rS8&tU1#wX6%"
_STRONG_METRICS = "zC3!vB6@nM9#kL2$jH5%gF8^dS1&aP4*"


def test_rejects_unknown_environment():
    with pytest.raises(ValidationError):
        Settings(environment="staging")


def test_debug_field_defaults_to_false():
    field = Settings.model_fields["debug"]
    assert field.default is False


def test_app_debug_matches_settings():
    from app.config import settings
    from app.main import app

    assert app.debug == settings.debug


def test_production_rejects_short_or_placeholder_secrets():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            environment="production",
            secret_key="too-short",
            health_check_secret=_STRONG_HEALTH,
            metrics_secret=_STRONG_METRICS,
        )

    with pytest.raises(ValidationError, match="HEALTH_CHECK_SECRET"):
        Settings(
            environment="production",
            secret_key=_STRONG_SECRET,
            health_check_secret="change-me-to-a-long-random-string-here",
            metrics_secret=_STRONG_METRICS,
        )

    with pytest.raises(ValidationError, match="METRICS_SECRET"):
        Settings(
            environment="production",
            secret_key=_STRONG_SECRET,
            health_check_secret=_STRONG_HEALTH,
            metrics_secret=None,
        )


def test_production_accepts_strong_secrets():
    cfg = Settings(
        environment="production",
        secret_key=_STRONG_SECRET,
        health_check_secret=_STRONG_HEALTH,
        metrics_secret=_STRONG_METRICS,
    )
    assert find_secret_issues(cfg) == []


def test_ignores_unrelated_compose_env_vars():
    cfg = Settings(
        environment="development",
        secret_key=_STRONG_SECRET,
        health_check_secret=_STRONG_HEALTH,
        cors_origins="http://localhost:3000",
        grafana_admin_password="some-grafana-password",
    )
    assert cfg.environment == "development"
