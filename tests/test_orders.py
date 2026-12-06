import asyncio
from uuid import uuid4

import anyio.to_thread
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.orders import get_db
from app.core.config import get_settings
from app.core.security import hash_api_key
from app.db.session import Base
from app.main import app
from app.models.restaurant import (
    AdminAuditEvent,
    PlatformAdminCredential,
    Restaurant,
    RestaurantCredential,
)

TEST_API_KEY = "test-api-key-for-orders"
TEST_ADMIN_API_KEY = "test-admin-api-key-with-at-least-32-chars"
TEST_BOOTSTRAP_KEY = "test-bootstrap-key-with-at-least-32-characters"


@pytest.fixture(autouse=True)
def configure_test_api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", TEST_API_KEY)
    monkeypatch.setenv("ADMIN_API_KEY", TEST_BOOTSTRAP_KEY)
    get_settings.cache_clear()


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)
    with TestingSessionLocal.begin() as db:
        db.add(Restaurant(id="default", name="Default restaurant"))
        db.add(
            PlatformAdminCredential(
                actor_id="test-operator",
                key_hash=hash_api_key(TEST_ADMIN_API_KEY),
            )
        )

    async def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.state.rate_limit_session_factory = TestingSessionLocal
    app.state.audit_session_factory = TestingSessionLocal

    # This sandbox cannot start AnyIO worker threads. Keep ASGI dispatch async,
    # but execute FastAPI's synchronous handlers inline for deterministic tests.
    async def run_sync_inline(function, *args, **kwargs):
        return function(*args, **kwargs)

    monkeypatch.setattr(anyio.to_thread, "run_sync", run_sync_inline)

    class LifecycleASGIClient:
        def db_session(self):
            return TestingSessionLocal()

        def request(self, method, url, *, headers=None, json=None):
            request_headers = {
                "X-API-Key": TEST_API_KEY,
                "Idempotency-Key": str(uuid4()),
            }
            request_headers.update(headers or {})

            async def send_request():
                async with (
                    app.router.lifespan_context(app),
                    AsyncClient(
                        transport=ASGITransport(app=app),
                        base_url="http://testserver",
                    ) as async_client,
                ):
                    return await async_client.request(
                        method,
                        url,
                        headers=request_headers,
                        json=json,
                    )

            return asyncio.run(send_request())

        def get(self, url, **kwargs):
            return self.request("GET", url, **kwargs)

        def post(self, url, **kwargs):
            return self.request("POST", url, **kwargs)

        def patch(self, url, **kwargs):
            return self.request("PATCH", url, **kwargs)

        def delete(self, url, **kwargs):
            return self.request("DELETE", url, **kwargs)

    yield LifecycleASGIClient()

    app.dependency_overrides.clear()
    app.state.rate_limit_session_factory = None
    app.state.audit_session_factory = None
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


def test_restaurants_cannot_read_or_change_each_others_orders(client, monkeypatch):
    with client.db_session() as db:
        db.add_all(
            [
                Restaurant(id="restaurant-a", name="Restaurant A"),
                Restaurant(id="restaurant-b", name="Restaurant B"),
                RestaurantCredential(
                    restaurant_id="restaurant-a",
                    key_hash=hash_api_key("key-a"),
                    role="restaurant_admin",
                ),
                RestaurantCredential(
                    restaurant_id="restaurant-b",
                    key_hash=hash_api_key("key-b"),
                    role="restaurant_admin",
                ),
            ]
        )
        db.commit()
    created = client.post(
        "/orders",
        headers={"X-API-Key": "key-a", "Idempotency-Key": "tenant-order-a"},
        json={
            "customer_name": "Cliente A",
            "order_type": "pickup",
            "items": [{"name": "Pizza", "quantity": 1}],
        },
    )
    order_id = created.json()["order_id"]
    independent_key = client.post(
        "/orders",
        headers={"X-API-Key": "key-b", "Idempotency-Key": "tenant-order-a"},
        json={
            "customer_name": "Cliente B",
            "order_type": "pickup",
            "items": [{"name": "Burger", "quantity": 1}],
        },
    )

    hidden = client.get(
        f"/orders/{order_id}", headers={"X-API-Key": "key-b"}
    )
    listing = client.get("/orders", headers={"X-API-Key": "key-b"})
    changed = client.patch(
        f"/orders/{order_id}/status",
        headers={"X-API-Key": "key-b"},
        json={"status": "cancelled"},
    )

    assert created.status_code == 201
    assert independent_key.status_code == 201
    assert hidden.status_code == 404
    assert len(listing.json()) == 1
    assert listing.json()[0]["customer_name"] == "Cliente B"
    assert changed.status_code == 404


def test_restaurant_provisioning_roles_and_credential_rotation(client):
    admin_headers = {"X-API-Key": TEST_ADMIN_API_KEY}
    created = client.post(
        "/admin/restaurants",
        headers=admin_headers,
        json={
            "restaurant_id": "pilot-restaurant",
            "name": "Pilot Restaurant",
            "phone_number": "+34910000000",
            "monthly_order_limit": 500,
        },
    )
    assert created.status_code == 201
    provisioned = created.json()
    restaurant_key = provisioned["api_key"]
    credential_id = provisioned["credential_id"]

    with client.db_session() as db:
        stored_credential = db.get(RestaurantCredential, credential_id)
        assert stored_credential.key_hash == hash_api_key(restaurant_key)
        assert stored_credential.key_hash != restaurant_key

    config = client.get(
        "/restaurants/me", headers={"X-API-Key": restaurant_key}
    )
    assert config.status_code == 200
    assert config.json()["id"] == "pilot-restaurant"

    operator_response = client.post(
        "/admin/restaurants/pilot-restaurant/credentials",
        headers=admin_headers,
        json={"role": "restaurant_operator"},
    )
    assert operator_response.status_code == 201
    operator_key = operator_response.json()["api_key"]
    denied_config = client.get(
        "/restaurants/me", headers={"X-API-Key": operator_key}
    )
    assert denied_config.status_code == 403

    rotated = client.post(
        f"/admin/credentials/{credential_id}/rotate",
        headers=admin_headers,
    )
    assert rotated.status_code == 200
    new_key = rotated.json()["api_key"]
    old_key_denied = client.get(
        "/orders", headers={"X-API-Key": restaurant_key}
    )
    new_key_allowed = client.get("/restaurants/me", headers={"X-API-Key": new_key})
    assert old_key_denied.status_code == 401
    assert new_key_allowed.status_code == 200

    admin_cannot_use_tenant_routes = client.get(
        "/orders", headers=admin_headers
    )
    assert admin_cannot_use_tenant_routes.status_code == 401

    with client.db_session() as db:
        audit = db.query(AdminAuditEvent).filter_by(
            operation="POST /admin/restaurants"
        ).one()
        assert audit.actor_id == "test-operator"
        assert audit.outcome == "success"


def test_bootstrap_key_only_issues_attributable_operator_credentials(client):
    bootstrap_response = client.post(
        "/admin/operators",
        headers={"X-API-Key": TEST_BOOTSTRAP_KEY},
        json={"operator_id": "alice.ops"},
    )
    assert bootstrap_response.status_code == 201
    operator_key = bootstrap_response.json()["api_key"]

    admin_list = client.get(
        "/admin/restaurants", headers={"X-API-Key": operator_key}
    )
    assert admin_list.status_code == 200
    bootstrap_cannot_manage_restaurants = client.get(
        "/admin/restaurants", headers={"X-API-Key": TEST_BOOTSTRAP_KEY}
    )
    assert bootstrap_cannot_manage_restaurants.status_code == 401

    with client.db_session() as db:
        credential = db.query(PlatformAdminCredential).filter_by(
            actor_id="alice.ops"
        ).one()
        assert credential.key_hash == hash_api_key(operator_key)
        audited_actor = db.query(AdminAuditEvent).filter_by(
            operation="GET /admin/restaurants", actor_id="alice.ops"
        ).first()
        assert audited_actor is not None


def test_platform_operator_rotation_and_last_operator_protection(client):
    bootstrap_response = client.post(
        "/admin/operators",
        headers={"X-API-Key": TEST_BOOTSTRAP_KEY},
        json={"operator_id": "replacement.ops"},
    )
    assert bootstrap_response.status_code == 201
    old_key = bootstrap_response.json()["api_key"]

    rotated = client.post(
        "/admin/operators/replacement.ops/rotate",
        headers={"X-API-Key": TEST_ADMIN_API_KEY},
    )
    assert rotated.status_code == 200
    new_key = rotated.json()["api_key"]
    assert client.get(
        "/admin/restaurants", headers={"X-API-Key": old_key}
    ).status_code == 401
    assert client.get(
        "/admin/restaurants", headers={"X-API-Key": new_key}
    ).status_code == 200

    revoked = client.delete(
        "/admin/operators/test-operator",
        headers={"X-API-Key": new_key},
    )
    assert revoked.status_code == 204
    last_operator = client.delete(
        "/admin/operators/replacement.ops",
        headers={"X-API-Key": new_key},
    )
    assert last_operator.status_code == 409


def test_shared_postgres_rate_limiter_returns_retry_after(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_IP_PER_MINUTE", "1")
    get_settings.cache_clear()
    assert client.get("/").status_code == 200
    limited = client.get("/")
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0


def test_request_body_size_is_bounded(client):
    too_large = {"padding": "x" * (1_048_600)}
    response = client.post("/integrations/retell/webhook", json=too_large)
    assert response.status_code == 413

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
