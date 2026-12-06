import hashlib
import hmac
import time
from datetime import UTC

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.orders import update_order_status
from app.api.retell import verify_retell_signature
from app.core.security import Principal, hash_api_key, verify_api_key
from app.db.session import Base
from app.models.order import Order
from app.models.restaurant import Restaurant, RestaurantCredential
from app.schemas.order import OrderCreate, OrderStatusUpdate
from app.services.orders import IdempotencyConflict, create_order


@pytest.fixture
def db_session():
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
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    session = session_factory()
    session.add(Restaurant(id="default", name="Default restaurant"))
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def sample_order(name: str = "Hamburguesa clásica") -> OrderCreate:
    return OrderCreate(
        customer_name="Juan Pérez",
        order_type="pickup",
        items=[{"name": name, "quantity": 1}],
    )


def test_create_order_persists_order(db_session):
    response = create_order(
        db_session, sample_order(), "call-1-order-1", restaurant_id="default"
    )

    assert response.status == "received"
    assert response.customer_name == "Juan Pérez"
    assert len(response.order_id) == 36
    assert len(db_session.scalars(select(Order)).all()) == 1


def test_create_order_is_idempotent(db_session):
    first = create_order(
        db_session, sample_order(), "call-2-order-1", restaurant_id="default"
    )
    replay = create_order(
        db_session, sample_order(), "call-2-order-1", restaurant_id="default"
    )

    assert replay.order_id == first.order_id
    assert len(db_session.scalars(select(Order)).all()) == 1


def test_idempotency_key_reuse_with_different_payload_conflicts(db_session):
    create_order(db_session, sample_order(), "call-3-order-1", restaurant_id="default")

    with pytest.raises(IdempotencyConflict):
        create_order(
            db_session,
            sample_order("Patatas fritas"),
            "call-3-order-1",
            restaurant_id="default",
        )

    assert len(db_session.scalars(select(Order)).all()) == 1


def test_failed_commit_rolls_back_session(db_session, monkeypatch):
    rollback = db_session.rollback
    rollback_called = False

    def fail_commit():
        raise SQLAlchemyError("simulated database failure")

    def tracked_rollback():
        nonlocal rollback_called
        rollback_called = True
        rollback()

    monkeypatch.setattr(db_session, "commit", fail_commit)
    monkeypatch.setattr(db_session, "rollback", tracked_rollback)

    with pytest.raises(SQLAlchemyError):
        create_order(
            db_session, sample_order(), "call-4-order-1", restaurant_id="default"
        )

    assert rollback_called
    assert len(db_session.new) == 0
    assert db_session.scalars(select(Order)).all() == []


def test_created_at_is_utc_and_timezone_aware(db_session):
    create_order(db_session, sample_order(), "call-5-order-1", restaurant_id="default")
    order = db_session.scalar(select(Order))

    assert order.created_at.tzinfo is not None
    assert order.created_at.utcoffset().total_seconds() == 0
    assert order.created_at.tzinfo == UTC


def test_status_update_commits_allowed_transition(db_session):
    created = create_order(
        db_session, sample_order(), "call-6-order-1", restaurant_id="default"
    )
    response = update_order_status(
        created.order_id,
        OrderStatusUpdate(status="confirmed"),
        db_session,
            Principal(
                "default",
                "restaurant_admin",
                frozenset({"orders:create", "orders:read", "orders:update", "restaurant:read"}),
            ),
    )

    assert response.status == "confirmed"
    assert db_session.get(Order, created.order_id).status == "confirmed"


def test_stale_status_update_returns_conflict(db_session, monkeypatch):
    created = create_order(
        db_session, sample_order(), "call-7-order-1", restaurant_id="default"
    )
    original_scalar = db_session.scalar
    transition_committed = False

    def scalar_then_commit_competing_transition(statement, **kwargs):
        nonlocal transition_committed
        order = original_scalar(statement, **kwargs)
        if not transition_committed:
            transition_committed = True
            db_session.execute(
                update(Order)
                .where(Order.id == created.order_id, Order.status == "received")
                .values(status="confirmed"),
                execution_options={"synchronize_session": False},
            )
            db_session.commit()
        return order

    monkeypatch.setattr(
        db_session, "scalar", scalar_then_commit_competing_transition
    )

    with pytest.raises(HTTPException) as exc_info:
        update_order_status(
            created.order_id,
            OrderStatusUpdate(status="cancelled"),
            db_session,
            Principal(
                "default",
                "restaurant_admin",
                frozenset({"orders:create", "orders:read", "orders:update", "restaurant:read"}),
            ),
        )

    assert exc_info.value.status_code == 409
    db_session.expire_all()
    assert db_session.get(Order, created.order_id).status == "confirmed"


def test_api_key_verification_resolves_hashed_credential(db_session):
    db_session.add(
        RestaurantCredential(
            restaurant_id="default",
            key_hash=hash_api_key("test-tenant-key"),
            role="restaurant_operator",
        )
    )
    db_session.commit()

    principal = verify_api_key("test-tenant-key", db_session)
    assert principal.restaurant_id == "default"
    assert principal.role == "restaurant_operator"
    assert "restaurant:read" not in principal.permissions

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key("invalid-key", db_session)

    assert exc_info.value.status_code == 401


def test_retell_signature_verification_matches_official_scheme():
    body = b'{"event":"call_ended","call":{"call_id":"call-1"}}'
    api_key = "retell-webhook-key"
    timestamp = str(int(time.time() * 1000))
    digest = hmac.new(
        api_key.encode(), (body.decode() + timestamp).encode(), hashlib.sha256
    ).hexdigest()
    signature = f"v={timestamp},d={digest}"

    assert verify_retell_signature(body, signature, api_key)
    assert not verify_retell_signature(body + b" ", signature, api_key)
    assert not verify_retell_signature(body, f"v=1,d={digest}", api_key)
