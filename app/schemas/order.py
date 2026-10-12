from typing import Literal

from pydantic import BaseModel, Field

OrderStatus = Literal[
    "received",
    "confirmed",
    "preparing",
    "completed",
    "cancelled",
]


class OrderItem(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0, le=100)


class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=100)
    order_type: Literal["pickup", "delivery"]
    items: list[OrderItem] = Field(min_length=1)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class OrderResponse(BaseModel):
    order_id: str
    status: OrderStatus
    customer_name: str
    order_type: str
    items: list[OrderItem]
