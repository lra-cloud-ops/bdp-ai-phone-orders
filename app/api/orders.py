from collections.abc import Generator

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_api_key
from app.db.session import SessionLocal
from app.models.order import Order
from app.schemas.order import (
    OrderCreate,
    OrderResponse,
    OrderStatusUpdate,
)
from app.services.orders import create_order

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
    db: Session = Depends(get_db),
) -> OrderResponse:
    return create_order(db, order)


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

    order.status = payload.status
    db.commit()
    db.refresh(order)

    return order_to_response(order)
