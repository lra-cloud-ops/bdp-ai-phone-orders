"""Add restaurant ownership to orders.

Revision ID: 0002_restaurant_isolation
Revises: 0001_initial_orders
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_restaurant_isolation"
down_revision: str | None = "0001_initial_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "restaurant_id" not in {
        column["name"] for column in inspector.get_columns("orders")
    }:
        op.add_column(
            "orders",
            sa.Column(
                "restaurant_id",
                sa.String(length=64),
                nullable=False,
                server_default="default",
            ),
        )
    indexes = {index["name"] for index in inspector.get_indexes("orders")}
    if "ix_orders_restaurant_id" not in indexes:
        op.create_index("ix_orders_restaurant_id", "orders", ["restaurant_id"])


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0002 is irreversible: downgrading would discard order tenant "
        "ownership. Roll back the application only to a multi-tenant-compatible "
        "release and keep the database schema forward."
    )
