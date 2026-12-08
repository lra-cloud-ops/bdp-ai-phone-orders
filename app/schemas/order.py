from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

OrderStatus = Literal[
    "received",
    "confirmed",
    "preparing",
    "completed",
    "cancelled",
]


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0, le=100)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    customer_name: str = Field(min_length=1, max_length=100)
    order_type: Literal["pickup", "delivery"]
    delivery_address: str | None = Field(
        default=None,
        min_length=1,
        max_length=250,
    )
    items: list[OrderItem] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_delivery_address(self):
        if self.order_type == "delivery" and not self.delivery_address:
            raise ValueError(
                "La dirección de entrega es obligatoria para pedidos a domicilio"
            )

        if self.order_type == "pickup" and self.delivery_address:
            raise ValueError(
                "Los pedidos para recoger no deben incluir dirección de entrega"
            )

        return self


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: OrderStatus


class OrderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_id: str
    status: OrderStatus
    customer_name: str
    order_type: str
    delivery_address: str | None = None
    items: list[OrderItem]
