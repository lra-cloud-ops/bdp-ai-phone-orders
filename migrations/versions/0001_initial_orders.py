"""Create the initial orders table.

Revision ID: 0001_initial_orders
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Sequence
from hashlib import sha256

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_orders"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("orders"):
        op.create_table(
            "orders",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("customer_name", sa.String(length=100), nullable=False),
            sa.Column("order_type", sa.String(length=20), nullable=False),
            sa.Column("delivery_address", sa.String(length=250), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("items", sa.JSON(), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "idempotency_key",
                name="uq_orders_idempotency_key",
            ),
        )
        return

    columns = {column["name"] for column in inspector.get_columns("orders")}
    required_legacy_columns = {
        "id",
        "customer_name",
        "order_type",
        "delivery_address",
        "status",
        "items",
        "created_at",
    }
    if not required_legacy_columns.issubset(columns):
        raise RuntimeError("Existing orders table does not match the legacy schema")

    if "idempotency_key" not in columns:
        op.add_column(
            "orders",
            sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        )
    if "request_hash" not in columns:
        op.add_column(
            "orders",
            sa.Column("request_hash", sa.String(length=64), nullable=True),
        )

    orders = sa.Table("orders", sa.MetaData(), autoload_with=bind)
    missing_values = bind.execute(
        sa.select(orders.c.id).where(
            sa.or_(
                orders.c.idempotency_key.is_(None),
                orders.c.request_hash.is_(None),
            )
        )
    ).all()
    for (order_id,) in missing_values:
        legacy_key = f"legacy-{order_id}"[:128]
        legacy_hash = sha256(f"legacy:{order_id}".encode()).hexdigest()
        bind.execute(
            orders.update()
            .where(orders.c.id == order_id)
            .values(idempotency_key=legacy_key, request_hash=legacy_hash)
        )

    unique_names = {
        constraint.get("name")
        for constraint in inspector.get_unique_constraints("orders")
    }
    unique_columns = {
        tuple(index.get("column_names") or ())
        for index in inspector.get_indexes("orders")
        if index.get("unique")
    }
    needs_unique_constraint = (
        "uq_orders_idempotency_key" not in unique_names
        and ("idempotency_key",) not in unique_columns
    )

    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("orders") as batch_op:
            if needs_unique_constraint:
                batch_op.create_unique_constraint(
                    "uq_orders_idempotency_key",
                    ["idempotency_key"],
                )
            batch_op.alter_column(
                "idempotency_key",
                existing_type=sa.String(length=128),
                nullable=False,
            )
            batch_op.alter_column(
                "request_hash",
                existing_type=sa.String(length=64),
                nullable=False,
            )
        return

    if needs_unique_constraint:
        op.create_unique_constraint(
            "uq_orders_idempotency_key",
            "orders",
            ["idempotency_key"],
        )

    op.alter_column(
        "orders",
        "idempotency_key",
        existing_type=sa.String(length=128),
        nullable=False,
    )
    op.alter_column(
        "orders",
        "request_hash",
        existing_type=sa.String(length=64),
        nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("orders"):
        return

    has_named_unique_constraint = "uq_orders_idempotency_key" in {
        constraint.get("name")
        for constraint in inspector.get_unique_constraints("orders")
    }
    columns = {column["name"] for column in inspector.get_columns("orders")}

    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("orders") as batch_op:
            if has_named_unique_constraint:
                batch_op.drop_constraint(
                    "uq_orders_idempotency_key",
                    type_="unique",
                )
            if "request_hash" in columns:
                batch_op.drop_column("request_hash")
            if "idempotency_key" in columns:
                batch_op.drop_column("idempotency_key")
        return

    if has_named_unique_constraint:
        op.drop_constraint("uq_orders_idempotency_key", "orders", type_="unique")

    if "request_hash" in columns:
        op.drop_column("orders", "request_hash")
    if "idempotency_key" in columns:
        op.drop_column("orders", "idempotency_key")
