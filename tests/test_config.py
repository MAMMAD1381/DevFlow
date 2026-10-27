import pytest
from pydantic import ValidationError

from app.config import Settings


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
