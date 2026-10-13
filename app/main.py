from fastapi import FastAPI

from app.api.orders import router as orders_router
from app.api.retell import router as retell_router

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
    return {"status": "healthy"}


app.include_router(orders_router)

app.include_router(retell_router)
