import hashlib
import time
from threading import Lock

from fastapi import HTTPException, status
from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.restaurant import RateLimitBucket

WINDOW_SECONDS = 60
_last_cleanup = 0
_cleanup_lock = Lock()


def _bucket_hash(kind: str, identity: str) -> str:
    return hashlib.sha256(f"{kind}\0{identity}".encode()).hexdigest()


def enforce_rate_limit(
    session: Session, kind: str, identity: str, limit: int
) -> None:
    now = int(time.time())
    window_id = now // WINDOW_SECONDS
    table = RateLimitBucket.__table__
    insert = (
        pg_insert(table)
        if session.get_bind().dialect.name == "postgresql"
        else sqlite_insert(table)
    )
    statement = insert.values(
        key_hash=_bucket_hash(kind, identity),
        window_id=window_id,
        request_count=1,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[table.c.key_hash],
        set_={
            "window_id": window_id,
            "request_count": case(
                (table.c.window_id == window_id, table.c.request_count + 1),
                else_=1,
            ),
        },
    ).returning(table.c.request_count)

    try:
        global _last_cleanup
        with _cleanup_lock:
            if now - _last_cleanup > 600:
                session.execute(
                    delete(table).where(table.c.window_id < window_id - 10)
                )
                _last_cleanup = now
        request_count = session.execute(statement).scalar_one()
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        # Fail closed. Database failures should not silently disable abuse controls.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Request protection is temporarily unavailable",
        ) from None

    if request_count > limit:
        retry_after = WINDOW_SECONDS - now % WINDOW_SECONDS
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_tenant_limit(session: Session, restaurant_id: str | None) -> None:
    if restaurant_id is None:
        return
    enforce_rate_limit(
        session,
        "tenant",
        restaurant_id,
        get_settings().rate_limit_tenant_per_minute,
    )
