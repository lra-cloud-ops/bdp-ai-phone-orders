import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.order import Order
from app.schemas.order import OrderCreate, OrderResponse


class IdempotencyConflict(Exception):
    """The key was already used for a different order payload."""


def _request_hash(order_data: OrderCreate) -> str:
    canonical = json.dumps(
        order_data.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _tenant_idempotency_key(restaurant_id: str, key: str) -> str:
    value = f"{restaurant_id}\0{key}".encode()
    return hashlib.sha256(value).hexdigest()


def _to_response(order: Order) -> OrderResponse:
    return OrderResponse(
        order_id=order.id,
        status=order.status,
        customer_name=order.customer_name,
        order_type=order.order_type,
        delivery_address=order.delivery_address,
        items=order.items,
    )


def create_order(
    db: Session,
    order_data: OrderCreate,
    idempotency_key: str,
    restaurant_id: str,
) -> OrderResponse:
    request_hash = _request_hash(order_data)
    scoped_key = _tenant_idempotency_key(restaurant_id, idempotency_key)
    order = Order(
        restaurant_id=restaurant_id,
        customer_name=order_data.customer_name,
        order_type=order_data.order_type,
        delivery_address=order_data.delivery_address,
        items=[item.model_dump() for item in order_data.items],
        status="received",
        idempotency_key=scoped_key,
        request_hash=request_hash,
    )

    db.add(order)
    try:
        db.commit()
        db.refresh(order)
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(Order).where(
                Order.restaurant_id == restaurant_id,
                Order.idempotency_key == scoped_key,
            )
        )
        if existing is None:
            raise
        if existing.request_hash != request_hash:
            raise IdempotencyConflict from None
        return _to_response(existing)
    except SQLAlchemyError:
        db.rollback()
        raise

    return _to_response(order)
