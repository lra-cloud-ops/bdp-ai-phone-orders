import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app import main


def test_health_reports_database_connection(monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(main, "engine", engine)

    try:
        assert main.health() == {"status": "healthy", "database": "connected"}
    finally:
        engine.dispose()


def test_health_returns_service_unavailable_when_database_fails(monkeypatch):
    class UnavailableEngine:
        def connect(self):
            raise OperationalError("SELECT 1", {}, RuntimeError("offline"))

    monkeypatch.setattr(main, "engine", UnavailableEngine())

    with pytest.raises(HTTPException) as exc_info:
        main.health()

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Database unavailable"
