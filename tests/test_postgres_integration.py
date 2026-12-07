import os
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.core.rate_limit import enforce_rate_limit
from app.db.base import Base
from app.models.order import Order
from app.models.restaurant import Restaurant, RestaurantCredential
from app.schemas.order import OrderCreate
from app.services.orders import IdempotencyConflict, create_order


def _test_database_url() -> str:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    if os.getenv("CI", "").lower() != "true" and os.getenv(
        "ALLOW_POSTGRES_TESTS"
    ) != "1":
        pytest.skip("Set ALLOW_POSTGRES_TESTS=1 to opt into isolated PostgreSQL tests")
    parsed = make_url(database_url)
    if (
        parsed.drivername != "postgresql+psycopg"
        or parsed.host not in {"localhost", "127.0.0.1", "postgres"}
        or parsed.database not in {"bdp_test", "ci"}
    ):
        pytest.fail("PostgreSQL integration tests require the dedicated test database")
    return database_url


@pytest.fixture
def postgres_sessions():
    database_url = _test_database_url()
    admin_engine = create_engine(database_url, poolclass=NullPool)
    schema = f"test_{uuid4().hex}"
    engine = None
    schema_created = False
    try:
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        schema_created = True

        engine = create_engine(
            database_url,
            poolclass=NullPool,
            connect_args={"options": f"-csearch_path={schema}"},
        )
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        yield factory, engine
    finally:
        try:
            if engine is not None:
                engine.dispose()
        finally:
            try:
                if schema_created:
                    with admin_engine.begin() as connection:
                        connection.exec_driver_sql(
                            f'DROP SCHEMA "{schema}" CASCADE'
                        )
            finally:
                admin_engine.dispose()


def _order(name: str = "Meal") -> OrderCreate:
    return OrderCreate(
        customer_name=name,
        order_type="pickup",
        items=[{"name": "Soup", "quantity": 1}],
    )


def _add_restaurants(session):
    session.add_all(
        [
            Restaurant(id="restaurant-a", name="Restaurant A"),
            Restaurant(id="restaurant-b", name="Restaurant B"),
        ]
    )
    # Sessions in these tests disable autoflush. Persist the parent rows now so
    # every later Order insert observes the real restaurants FK targets.
    session.flush()


def test_postgres_constraints_indexes_and_foreign_keys(postgres_sessions):
    sessions, engine = postgres_sessions
    inspector = inspect(engine)
    assert "ix_orders_restaurant_id" in {
        index["name"] for index in inspector.get_indexes("orders")
    }
    order_foreign_keys = inspector.get_foreign_keys("orders")
    assert any(
        foreign_key["referred_table"] == "restaurants"
        and foreign_key["constrained_columns"] == ["restaurant_id"]
        for foreign_key in order_foreign_keys
    )
    assert any(
        unique["name"] == "uq_restaurant_credentials_key_hash"
        for unique in inspector.get_unique_constraints("restaurant_credentials")
    )

    with sessions.begin() as session:
        _add_restaurants(session)
        session.add(
            RestaurantCredential(
                restaurant_id="restaurant-a",
                key_hash="a" * 64,
                role="restaurant_admin",
            )
        )
    with sessions() as session:
        session.add(
            RestaurantCredential(
                restaurant_id="restaurant-b",
                key_hash="a" * 64,
                role="restaurant_admin",
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        session.add(
            Order(
                restaurant_id="missing-restaurant",
                customer_name="No tenant",
                order_type="pickup",
                items=[{"name": "Soup", "quantity": 1}],
                idempotency_key="b" * 64,
                request_hash="c" * 64,
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_ci_postgres_database_has_migrated_schema():
    if os.getenv("CI", "").lower() != "true":
        pytest.skip("This check runs against the CI PostgreSQL service")
    database_url = os.environ["DATABASE_URL"]
    parsed = make_url(database_url)
    if parsed.host not in {"localhost", "127.0.0.1"} or parsed.database != "bdp_test":
        pytest.fail("DATABASE_URL is not the isolated CI PostgreSQL database")
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            revision = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar_one()
            assert revision == "0004_runtime_security"
            assert "default" in set(
                connection.exec_driver_sql("SELECT id FROM restaurants").scalars()
            )
            inspector = inspect(connection)
            order_columns = {
                column["name"]: column for column in inspector.get_columns("orders")
            }
            assert order_columns["restaurant_id"]["nullable"] is False
            assert order_columns["restaurant_id"]["default"] is None
            assert order_columns["restaurant_id"]["type"].length == 63
            assert order_columns["created_at"]["type"].timezone is True
            assert "ix_orders_restaurant_id" in {
                index["name"] for index in inspector.get_indexes("orders")
            }
            assert "uq_orders_idempotency_key" in {
                constraint["name"]
                for constraint in inspector.get_unique_constraints("orders")
            }
            assert "uq_restaurant_credentials_key_hash" in {
                constraint["name"]
                for constraint in inspector.get_unique_constraints(
                    "restaurant_credentials"
                )
            }
            assert any(
                foreign_key["referred_table"] == "restaurants"
                for foreign_key in inspector.get_foreign_keys("orders")
            )
    finally:
        engine.dispose()


def test_postgres_idempotency_transaction_and_tenant_isolation(postgres_sessions):
    sessions, _ = postgres_sessions
    with sessions() as session:
        _add_restaurants(session)
        first = create_order(
            session, _order("A"), "same-client-key", restaurant_id="restaurant-a"
        )
        replay = create_order(
            session, _order("A"), "same-client-key", restaurant_id="restaurant-a"
        )
        other_tenant = create_order(
            session, _order("B"), "same-client-key", restaurant_id="restaurant-b"
        )
        assert replay.order_id == first.order_id
        assert other_tenant.order_id != first.order_id
        assert session.scalar(select(Order).where(Order.restaurant_id == "restaurant-a")).id == first.order_id
        assert session.scalar(select(Order).where(Order.restaurant_id == "restaurant-b")).id == other_tenant.order_id
        with pytest.raises(IdempotencyConflict):
            create_order(
                session,
                _order("Changed"),
                "same-client-key",
                restaurant_id="restaurant-a",
            )
        persisted = session.get(Order, first.order_id)
        assert persisted.created_at.utcoffset().total_seconds() == 0


def test_postgres_conditional_update_rejects_stale_writer(postgres_sessions):
    sessions, _ = postgres_sessions
    with sessions() as setup_session:
        _add_restaurants(setup_session)
        created = create_order(
            setup_session,
            _order(),
            str(uuid4()),
            restaurant_id="restaurant-a",
        )

    with sessions() as first, sessions() as second:
        stale = first.get(Order, created.order_id)
        assert stale.status == "received"
        second.execute(
            update(Order)
            .where(Order.id == created.order_id, Order.status == "received")
            .values(status="confirmed")
        )
        second.commit()

        result = first.execute(
            update(Order)
            .where(
                Order.id == created.order_id,
                Order.restaurant_id == "restaurant-a",
                Order.status == stale.status,
            )
            .values(status="cancelled")
        )
        assert result.rowcount == 0
        first.rollback()
        assert first.get(Order, created.order_id).status == "confirmed"


def test_postgres_pagination_is_tenant_scoped_and_stable(postgres_sessions):
    sessions, _ = postgres_sessions
    tenant_a_ids = []
    with sessions() as session:
        _add_restaurants(session)
        for index in range(3):
            response = create_order(
                session,
                _order(f"A-{index}"),
                str(uuid4()),
                restaurant_id="restaurant-a",
            )
            tenant_a_ids.append(response.order_id)
        create_order(
            session,
            _order("B"),
            str(uuid4()),
            restaurant_id="restaurant-b",
        )

    with sessions() as session:
        statement = (
            select(Order)
            .where(Order.restaurant_id == "restaurant-a")
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(2)
            .offset(1)
        )
        page = session.scalars(statement).all()
        assert len(page) == 2
        assert all(order.restaurant_id == "restaurant-a" for order in page)
        assert len({order.id for order in page}) == 2


def test_postgres_shared_rate_limit_returns_retry_after(postgres_sessions):
    sessions, _ = postgres_sessions
    key = f"rate-limit-test-{uuid4()}"
    with sessions() as session:
        enforce_rate_limit(session, "tenant", key, 1)
        with pytest.raises(HTTPException) as limited:
            enforce_rate_limit(session, "tenant", key, 1)
        assert limited.value.status_code == 429
        assert int(limited.value.headers["Retry-After"]) > 0
