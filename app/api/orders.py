from collections.abc import Generator

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.schemas.order import OrderCreate, OrderResponse
from app.services.orders import create_order

router = APIRouter(prefix="/orders", tags=["Orders"])


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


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
