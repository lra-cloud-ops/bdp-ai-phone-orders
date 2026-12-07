"""Add shared rate limits and attributable platform administration.

Revision ID: 0004_runtime_security
Revises: 0003_restaurant_auth
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_runtime_security"
down_revision: str | None = "0003_restaurant_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_restaurants_retell_agent_id",
        "restaurants",
        ["retell_agent_id"],
        unique=True,
        postgresql_where=sa.text("retell_agent_id IS NOT NULL"),
        sqlite_where=sa.text("retell_agent_id IS NOT NULL"),
    )
    op.create_index(
        "uq_restaurants_phone_number",
        "restaurants",
        ["phone_number"],
        unique=True,
        postgresql_where=sa.text("phone_number IS NOT NULL"),
        sqlite_where=sa.text("phone_number IS NOT NULL"),
    )
    op.create_table(
        "rate_limit_buckets",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("window_id", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key_hash"),
    )
    op.create_index(
        "ix_rate_limit_buckets_window", "rate_limit_buckets", ["window_id"]
    )
    op.create_table(
        "platform_admin_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "length(actor_id) BETWEEN 1 AND 64",
            name="ck_platform_admin_actor_id_length",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "actor_id", name="uq_platform_admin_credentials_actor"
        ),
        sa.UniqueConstraint("key_hash", name="uq_platform_admin_credentials_hash"),
    )
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=160), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_admin_audit_events_occurred_at", "admin_audit_events", ["occurred_at"]
    )
    op.create_index(
        "ix_admin_audit_events_actor_occurred",
        "admin_audit_events",
        ["actor_id", "occurred_at"],
    )


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0004 is irreversible: downgrading would discard rate-limit "
        "and administrative audit data. Keep the database schema forward."
    )
