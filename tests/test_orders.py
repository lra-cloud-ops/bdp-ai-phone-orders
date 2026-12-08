import asyncio
import hashlib
import hmac
import json
import os
import time
from uuid import uuid4

import anyio.to_thread
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.orders import get_db
from app.db.session import Base
from app.main import app

TEST_API_KEY = "test-api-key-for-orders"


@pytest.fixture(autouse=True)
def configure_test_api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", TEST_API_KEY)


@pytest.fixture
def client(monkeypatch):
    test_database_url = os.getenv("TEST_DATABASE_URL")
    if test_database_url:
        engine = create_engine(test_database_url)
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    async def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    async def run_sync_inline(function, *args, **kwargs):
        return function(*args, **kwargs)

    monkeypatch.setattr(anyio.to_thread, "run_sync", run_sync_inline)

    class SyncASGIClient:
        def request(self, method, url, *, headers=None, json=None, content=None):
            request_headers = {
                "X-API-Key": TEST_API_KEY,
                "Idempotency-Key": str(uuid4()),
            }
            request_headers.update(headers or {})

            async def send_request():
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as async_client:
                    return await async_client.request(
                        method,
                        url,
                        headers=request_headers,
                        json=json,
                        content=content,
                    )

            return asyncio.run(send_request())

        def get(self, url, **kwargs):
            return self.request("GET", url, **kwargs)

        def post(self, url, **kwargs):
            return self.request("POST", url, **kwargs)

        def patch(self, url, **kwargs):
            return self.request("PATCH", url, **kwargs)

    yield SyncASGIClient()

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

def test_create_order_success(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 2},
                {"name": "Patatas fritas", "quantity": 1},
            ],
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["status"] == "received"
    assert data["customer_name"] == "Juan Pérez"
    assert len(data["order_id"]) > 0
    assert len(data["items"]) == 2


def test_create_order_idempotency_conflict_returns_409(client):
    headers = {"Idempotency-Key": "http-conflicting-payload"}
    first = client.post(
        "/orders",
        headers=headers,
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [{"name": "Hamburguesa clásica", "quantity": 1}],
        },
    )
    conflicting = client.post(
        "/orders",
        headers=headers,
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [{"name": "Patatas fritas", "quantity": 1}],
        },
    )

    assert first.status_code == 201
    assert conflicting.status_code == 409


def test_create_order_without_items(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [],
        },
    )

    assert response.status_code == 422


def test_create_order_invalid_order_type(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "restaurant",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 1}
            ],
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {
            "customer_name": "Ana",
            "order_type": "pickup",
            "phone_number": "+34123456789",
            "items": [{"name": "Hamburguesa", "quantity": 1}],
        },
        {
            "customer_name": "Ana",
            "order_type": "pickup",
            "items": [
                {
                    "name": "Hamburguesa",
                    "quantity": 1,
                    "modifiers": ["sin cebolla"],
                }
            ],
        },
    ],
)
def test_create_order_rejects_unknown_fields(client, payload):
    response = client.post("/orders", json=payload)

    assert response.status_code == 422


def test_create_order_rejects_whitespace_only_required_strings(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": "   ",
            "order_type": "pickup",
            "items": [{"name": "Hamburguesa", "quantity": 1}],
        },
    )

    assert response.status_code == 422


def test_create_order_strips_surrounding_whitespace(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": " Ana Pérez ",
            "order_type": "pickup",
            "items": [{"name": " Hamburguesa ", "quantity": 1}],
        },
    )

    assert response.status_code == 201
    assert response.json()["customer_name"] == "Ana Pérez"
    assert response.json()["items"][0]["name"] == "Hamburguesa"


def test_list_orders(client):
    client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 2}
            ],
        },
    )

    response = client.get("/orders")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["customer_name"] == "Juan Pérez"


def test_get_order_by_id(client):
    create_response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 2}
            ],
        },
    )

    order_id = create_response.json()["order_id"]

    response = client.get(f"/orders/{order_id}")

    assert response.status_code == 200
    assert response.json()["order_id"] == order_id
    assert response.json()["customer_name"] == "Juan Pérez"


def test_get_order_not_found(client):
    response = client.get("/orders/nonexistent-order-id")

    assert response.status_code == 404
    assert response.json()["detail"] == "Pedido no encontrado"

def test_update_order_status(client):
    create_response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 2}
            ],
        },
    )

    order_id = create_response.json()["order_id"]

    response = client.patch(
        f"/orders/{order_id}/status",
        json={"status": "confirmed"},
    )

    assert response.status_code == 200
    assert response.json()["order_id"] == order_id
    assert response.json()["status"] == "confirmed"


def test_update_order_status_not_found(client):
    response = client.patch(
        "/orders/nonexistent-order-id/status",
        json={"status": "confirmed"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Pedido no encontrado"


def test_update_order_status_invalid(client):
    create_response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 1}
            ],
        },
    )

    order_id = create_response.json()["order_id"]

    response = client.patch(
        f"/orders/{order_id}/status",
        json={"status": "invalid_status"},
    )

    assert response.status_code == 422

def test_completed_order_cannot_return_to_preparing(client):
    create_response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [
                {"name": "Hamburguesa clásica", "quantity": 1}
            ],
        },
    )

    assert create_response.status_code == 201
    order_id = create_response.json()["order_id"]

    transitions = ["confirmed", "preparing", "completed"]

    for new_status in transitions:
        response = client.patch(
            f"/orders/{order_id}/status",
            json={"status": new_status},
        )
        assert response.status_code == 200
        assert response.json()["status"] == new_status

    response = client.patch(
        f"/orders/{order_id}/status",
        json={"status": "preparing"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se permite cambiar el estado de 'completed' a 'preparing'"
    )


def test_create_order_without_api_key(client):
    response = client.post(
        "/orders",
        headers={"X-API-Key": ""},
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [{"name": "Hamburguesa clásica", "quantity": 1}],
        },
    )

    assert response.status_code == 401


def test_create_order_with_invalid_api_key(client):
    response = client.post(
        "/orders",
        headers={"X-API-Key": "invalid-key"},
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [{"name": "Hamburguesa clásica", "quantity": 1}],
        },
    )

    assert response.status_code == 401


def test_create_order_with_valid_api_key(client):
    response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [{"name": "Hamburguesa clásica", "quantity": 1}],
        },
    )

    assert response.status_code == 201

def test_list_orders_without_api_key(client):
    response = client.get(
        "/orders",
        headers={"X-API-Key": ""},
    )

    assert response.status_code == 401


def test_get_order_without_api_key(client):
    response = client.get(
        "/orders/nonexistent-order-id",
        headers={"X-API-Key": ""},
    )

    assert response.status_code == 401


def test_update_order_status_without_api_key(client):
    response = client.patch(
        "/orders/nonexistent-order-id/status",
        headers={"X-API-Key": ""},
        json={"status": "confirmed"},
    )

    assert response.status_code == 401


def test_retell_endpoint_rejects_missing_signature(client, monkeypatch):
    monkeypatch.setenv("RETELL_API_KEY", "webhook-test-key-with-sufficient-length")

    response = client.post("/integrations/retell/orders", content=b"{}")

    assert response.status_code == 401


def test_retell_endpoint_rejects_stale_signature(client, monkeypatch):
    api_key = "webhook-test-key-with-sufficient-length"
    monkeypatch.setenv("RETELL_API_KEY", api_key)
    body = b"{}"
    timestamp = str(int(time.time() * 1000) - 6 * 60 * 1000)
    digest = hmac.new(
        api_key.encode(), body + timestamp.encode(), hashlib.sha256
    ).hexdigest()

    response = client.post(
        "/integrations/retell/orders",
        headers={"X-Retell-Signature": f"v={timestamp},d={digest}"},
        content=body,
    )

    assert response.status_code == 401


def test_retell_endpoint_does_not_create_orders_without_mapping(client, monkeypatch):
    api_key = "webhook-test-key-with-sufficient-length"
    monkeypatch.setenv("RETELL_API_KEY", api_key)
    body = json.dumps({"event": "call_analyzed", "call": {}}, separators=(",", ":")).encode()
    timestamp = str(int(time.time() * 1000))
    digest = hmac.new(
        api_key.encode(), body + timestamp.encode(), hashlib.sha256
    ).hexdigest()

    response = client.post(
        "/integrations/retell/orders",
        headers={"X-Retell-Signature": f"v={timestamp},d={digest}"},
        content=body,
    )

    assert response.status_code == 501
    assert client.get("/orders").json() == []
