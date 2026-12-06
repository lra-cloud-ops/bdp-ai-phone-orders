from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

OrderStatus = Literal[
    "received",
    "confirmed",
    "preparing",
    "completed",
    "cancelled",
]


class OrderItem(BaseModel):
    name: Annotated[
        str, StringConstraints(min_length=1, max_length=100, strip_whitespace=True)
    ]
    quantity: int = Field(gt=0, le=100)


class OrderCreate(BaseModel):
    customer_name: Annotated[
        str, StringConstraints(min_length=1, max_length=100, strip_whitespace=True)
    ]
    order_type: Literal["pickup", "delivery"]
    delivery_address: Annotated[
        str | None,
        StringConstraints(min_length=1, max_length=250, strip_whitespace=True),
    ] = None
    items: list[OrderItem] = Field(min_length=1, max_length=50)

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
    status: OrderStatus


class OrderResponse(BaseModel):
    order_id: str
    status: OrderStatus
    customer_name: str
    order_type: str
    delivery_address: str | None = None
    items: list[OrderItem]
