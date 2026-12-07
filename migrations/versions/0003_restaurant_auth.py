"""Add restaurant records, credentials, and order foreign key.

Revision ID: 0003_restaurant_auth
Revises: 0002_restaurant_isolation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_restaurant_auth"
down_revision: str | None = "0002_restaurant_isolation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "restaurants",
        sa.Column("id", sa.String(length=63), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column("retell_agent_id", sa.String(length=128), nullable=True),
        sa.Column("monthly_order_limit", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "length(id) BETWEEN 1 AND 63 AND id = lower(id) AND id NOT LIKE '% %'",
            name="ck_restaurants_id_format",
        ),
        sa.CheckConstraint(
            "monthly_order_limit IS NULL OR monthly_order_limit >= 0",
            name="ck_restaurants_monthly_order_limit",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        sa.text(
            "INSERT INTO restaurants (id, name, is_active) "
            "VALUES ('default', 'Legacy default restaurant', true)"
        )
    )
    op.create_table(
        "restaurant_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("restaurant_id", sa.String(length=63), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role IN ('restaurant_admin', 'restaurant_operator')",
            name="ck_restaurant_credentials_role",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name="fk_restaurant_credentials_restaurant_id_restaurants",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash", name="uq_restaurant_credentials_key_hash"),
    )
    op.create_index(
        "ix_restaurant_credentials_restaurant_active",
        "restaurant_credentials",
        ["restaurant_id", "revoked_at"],
    )
    with op.batch_alter_table("orders") as batch_op:
        batch_op.alter_column(
            "restaurant_id",
            existing_type=sa.String(length=64),
            type_=sa.String(length=63),
            existing_nullable=False,
            server_default=None,
        )
        batch_op.create_foreign_key(
            "fk_orders_restaurant_id_restaurants",
            "restaurants",
            ["restaurant_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0003 is irreversible: downgrading would discard restaurant "
        "credentials and ownership. Roll back the application only to a "
        "multi-tenant-compatible release; keep the database schema forward."
    )
