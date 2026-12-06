from collections.abc import Generator

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import verify_api_key
from app.db.session import SessionLocal
from app.models.order import Order
from app.schemas.order import (
    OrderCreate,
    OrderResponse,
    OrderStatusUpdate,
)
from app.services.orders import IdempotencyConflict, create_order

router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
    dependencies=[Depends(verify_api_key)],
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def order_to_response(order: Order) -> OrderResponse:
    return OrderResponse(
        order_id=order.id,
        status=order.status,
        customer_name=order.customer_name,
        order_type=order.order_type,
        delivery_address=order.delivery_address,
        items=order.items,
    )


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def receive_order(
    order: OrderCreate,
    idempotency_key: str = Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
    ),
    db: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return create_order(db, order, idempotency_key)
    except IdempotencyConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La clave de idempotencia ya se utilizó con otro pedido",
        ) from None


@router.get("", response_model=list[OrderResponse])
def list_orders(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[OrderResponse]:
    statement = (
        select(Order)
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    orders = db.scalars(statement).all()
    return [order_to_response(order) for order in orders]


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    db: Session = Depends(get_db),
) -> OrderResponse:
    order = db.get(Order, order_id)

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pedido no encontrado",
        )

    return order_to_response(order)


@router.patch(
    "/{order_id}/status",
    response_model=OrderResponse,
)
def update_order_status(
    order_id: str,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
) -> OrderResponse:
    order = db.get(Order, order_id)

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pedido no encontrado",
        )

    allowed_transitions = {
        "received": {"confirmed", "cancelled"},
        "confirmed": {"preparing", "cancelled"},
        "preparing": {"completed", "cancelled"},
        "completed": set(),
        "cancelled": set(),
    }

    if payload.status not in allowed_transitions[order.status]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se permite cambiar el estado de "
                f"'{order.status}' a '{payload.status}'"
            ),
        )

    try:
        result = db.execute(
            update(Order)
            .where(Order.id == order_id, Order.status == order.status)
            .values(status=payload.status)
        )
        if result.rowcount != 1:
            db.rollback()
            current_order = db.get(Order, order_id)
            if current_order is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Pedido no encontrado",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "El pedido cambió durante la actualización; "
                    "vuelve a consultar su estado"
                ),
            )

        db.commit()
        updated_order = db.get(Order, order_id, populate_existing=True)
    except SQLAlchemyError:
        db.rollback()
        raise

    return order_to_response(updated_order)
