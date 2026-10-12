import pytest
from fastapi.testclient import TestClient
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
def client():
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

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(
        app,
        headers={"X-API-Key": TEST_API_KEY},
    ) as test_client:
        yield test_client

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
