from fastapi import FastAPI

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
        "message": "API iniciada correctamente",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}
