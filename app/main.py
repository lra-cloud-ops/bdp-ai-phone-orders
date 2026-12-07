from fastapi import FastAPI
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.orders import router as orders_router
from app.api.retell import router as retell_router
from app.db.session import engine

app = FastAPI(
    title="BDP AI Phone Orders",
    description="API para gestionar pedidos telefónicos de restaurantes",
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "project": "BDP AI Phone Orders",
        "status": "running",
    }


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    return {"status": "healthy", "database": "connected"}


app.include_router(orders_router)

app.include_router(retell_router)
