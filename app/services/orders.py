from sqlalchemy.orm import Session

from app.models.order import Order
from app.schemas.order import OrderCreate, OrderResponse


def create_order(db: Session, order_data: OrderCreate) -> OrderResponse:
    order = Order(
        customer_name=order_data.customer_name,
        order_type=order_data.order_type,
        delivery_address=order_data.delivery_address,
        items=[item.model_dump() for item in order_data.items],
        status="received",
    )

    db.add(order)
    db.commit()
    db.refresh(order)

    return OrderResponse(
        order_id=order.id,
        status=order.status,
        customer_name=order.customer_name,
        order_type=order.order_type,
        delivery_address=order.delivery_address,
        items=order_data.items,
    )
