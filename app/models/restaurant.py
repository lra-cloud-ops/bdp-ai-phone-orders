from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint(
            "length(id) BETWEEN 1 AND 63 AND id = lower(id) AND id NOT LIKE '% %'",
            name="ck_restaurants_id_format",
        ),
        CheckConstraint(
            "monthly_order_limit IS NULL OR monthly_order_limit >= 0",
            name="ck_restaurants_monthly_order_limit",
        ),
        Index(
            "uq_restaurants_retell_agent_id",
            "retell_agent_id",
            unique=True,
            postgresql_where=text("retell_agent_id IS NOT NULL"),
            sqlite_where=text("retell_agent_id IS NOT NULL"),
        ),
        Index(
            "uq_restaurants_phone_number",
            "phone_number",
            unique=True,
            postgresql_where=text("phone_number IS NOT NULL"),
            sqlite_where=text("phone_number IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(63), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(32))
    retell_agent_id: Mapped[str | None] = mapped_column(String(128))
    monthly_order_limit: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    credentials: Mapped[list["RestaurantCredential"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RestaurantCredential(Base):
    __tablename__ = "restaurant_credentials"
    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_restaurant_credentials_key_hash"),
        CheckConstraint(
            "role IN ('restaurant_admin', 'restaurant_operator')",
            name="ck_restaurant_credentials_role",
        ),
        Index("ix_restaurant_credentials_restaurant_active", "restaurant_id", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(63),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
    )
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    restaurant: Mapped[Restaurant] = relationship(back_populates="credentials")


class RateLimitBucket(Base):
    __tablename__ = "rate_limit_buckets"
    __table_args__ = (Index("ix_rate_limit_buckets_window", "window_id"),)

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_id: Mapped[int] = mapped_column(Integer, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False)


class PlatformAdminCredential(Base):
    __tablename__ = "platform_admin_credentials"
    __table_args__ = (
        UniqueConstraint("actor_id", name="uq_platform_admin_credentials_actor"),
        UniqueConstraint("key_hash", name="uq_platform_admin_credentials_hash"),
        CheckConstraint(
            "length(actor_id) BETWEEN 1 AND 64",
            name="ck_platform_admin_actor_id_length",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AdminAuditEvent(Base):
    __tablename__ = "admin_audit_events"
    __table_args__ = (
        Index("ix_admin_audit_events_occurred_at", "occurred_at"),
        Index("ix_admin_audit_events_actor_occurred", "actor_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(160), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
