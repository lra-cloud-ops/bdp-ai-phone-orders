from fastapi import APIRouter, status

from app.schemas.order import OrderCreate, OrderResponse
from app.services.orders import create_order

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def receive_order(order: OrderCreate) -> OrderResponse:
    return create_order(order)
