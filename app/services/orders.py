from uuid import uuid4

from app.schemas.order import OrderCreate, OrderResponse


def create_order(order: OrderCreate) -> OrderResponse:
    return OrderResponse(
        order_id=str(uuid4()),
        status="received",
        customer_name=order.customer_name,
        order_type=order.order_type,
        items=order.items,
    )
