import hmac
import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.schemas.order import OrderCreate, OrderResponse
from app.services.orders import IdempotencyConflict, create_order

# Cargar siempre el mismo archivo .env del proyecto.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=False)

router = APIRouter(
    prefix="/integrations/retell",
    tags=["Retell AI"],
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def verify_retell_token(
    x_retell_token: str | None = Header(
        default=None,
        alias="X-Retell-Token",
    ),
) -> None:
    expected_token = os.getenv("RETELL_API_KEY")

    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Autenticación de Retell no configurada",
        )

    if not x_retell_token or not hmac.compare_digest(
        x_retell_token,
        expected_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de Retell inválidas",
        )


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_retell_token)],
)
def receive_retell_order(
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
