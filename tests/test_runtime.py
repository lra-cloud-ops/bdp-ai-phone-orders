import os

import pytest

from app.main import validate_production_config
from app.runtime import configure_database_url


def test_runtime_preserves_managed_database_url_without_database_host(monkeypatch):
    database_url = (
        "postgresql+psycopg://service:remote-secret@db.example.test/orders"
        "?sslmode=verify-full"
    )
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("POSTGRES_PASSWORD", "local-compose-secret")
    monkeypatch.delenv("DATABASE_HOST", raising=False)

    configure_database_url()

    assert os.environ["DATABASE_URL"] == database_url


def test_runtime_builds_local_database_url_when_host_is_explicit(monkeypatch):
    monkeypatch.setenv("DATABASE_HOST", "db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret:with/special characters")
    monkeypatch.setenv("POSTGRES_USER", "orders user")
    monkeypatch.setenv("POSTGRES_DB", "orders database")

    configure_database_url()

    from sqlalchemy.engine import make_url

    database_url = make_url(os.environ["DATABASE_URL"])
    assert database_url.host == "db"
    assert database_url.username == "orders user"
    assert database_url.password == "secret:with/special characters"
    assert database_url.database == "orders database"


def test_production_accepts_managed_postgres_without_local_password(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "PRODUCTION", True)
    monkeypatch.setenv("API_KEY", "a" * 40)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://service:remote-password-" + "x" * 40
        + "@db.example.test/orders?sslmode=verify-full",
    )
    monkeypatch.delenv("DATABASE_HOST", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.delenv("RETELL_API_KEY", raising=False)

    validate_production_config()


def test_production_rejects_remote_postgres_without_certificate_validation(
    monkeypatch,
):
    from app import main

    monkeypatch.setattr(main, "PRODUCTION", True)
    monkeypatch.setenv("API_KEY", "a" * 40)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://service:remote-password-" + "x" * 40
        + "@db.example.test/orders?sslmode=require",
    )
    monkeypatch.delenv("DATABASE_HOST", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.delenv("RETELL_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="sslmode=verify-full"):
        validate_production_config()
