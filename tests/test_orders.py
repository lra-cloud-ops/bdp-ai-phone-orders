from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_create_order_success():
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


def test_create_order_without_items():
    response = client.post(
        "/orders",
        json={
            "customer_name": "Juan Pérez",
            "order_type": "pickup",
            "items": [],
        },
    )

    assert response.status_code == 422


def test_create_order_invalid_order_type():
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
