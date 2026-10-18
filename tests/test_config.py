import pytest
from pydantic import ValidationError

from app.config import Settings


def test_rejects_unknown_environment():
    with pytest.raises(ValidationError):
        Settings(environment="staging")
