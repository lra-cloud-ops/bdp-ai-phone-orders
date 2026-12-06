import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_requires_explicit_postgres_url_and_platform_key(monkeypatch):
    # Keep every Settings field independent of variables inherited from CI.
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    with pytest.raises(ValidationError, match="DATABASE_URL must be explicit"):
        Settings(
            _env_file=None,
            app_env="production",
            admin_api_key="a" * 40,
        )

    with pytest.raises(ValidationError, match="psycopg PostgreSQL driver"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="sqlite:///./db.sqlite",
            admin_api_key="a" * 40,
        )

    with pytest.raises(ValidationError, match="ADMIN_API_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql+psycopg://user:pass@localhost/db",
        )
