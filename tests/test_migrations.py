
import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.pool import StaticPool


def test_legacy_sqlite_migrates_forward_and_refuses_destructive_downgrade(
    monkeypatch,
):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    engine = sa.create_engine("sqlite://", poolclass=StaticPool)
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
    )
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", "sqlite://")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            """CREATE TABLE orders (
                id VARCHAR(36) NOT NULL PRIMARY KEY,
                customer_name VARCHAR(100) NOT NULL,
                order_type VARCHAR(20) NOT NULL,
                delivery_address VARCHAR(250),
                status VARCHAR(30) NOT NULL,
                items JSON NOT NULL,
                created_at DATETIME NOT NULL
            )"""
        )
        connection.exec_driver_sql(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-order",
                "Legacy",
                "pickup",
                None,
                "received",
                '[{"name":"Soup","quantity":1}]',
                "2026-01-01 10:00:00",
            ),
        )
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

        order = connection.execute(
            sa.text(
                "SELECT restaurant_id, idempotency_key, request_hash FROM orders"
            )
        ).one()
        assert order.restaurant_id == "default"
        assert order.idempotency_key.startswith("legacy-")
        assert len(order.request_hash) == 64
        assert connection.exec_driver_sql(
            "SELECT id FROM restaurants WHERE id='default'"
        ).scalar_one() == "default"
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []

        order_columns = {
            column["name"]: column
            for column in sa.inspect(connection).get_columns("orders")
        }
        assert order_columns["restaurant_id"]["default"] is None
        assert any(
            foreign_key["referred_table"] == "restaurants"
            for foreign_key in sa.inspect(connection).get_foreign_keys("orders")
        )

        with pytest.raises(RuntimeError, match="irreversible"):
            command.downgrade(config, "0002_restaurant_isolation")

        assert connection.exec_driver_sql(
            "SELECT version_num FROM alembic_version"
        ).scalar_one() == "0004_runtime_security"
        assert connection.exec_driver_sql(
            "SELECT id FROM orders WHERE id='legacy-order'"
        ).scalar_one() == "legacy-order"

    engine.dispose()
