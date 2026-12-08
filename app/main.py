import json
import logging
import os
import time
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.orders import router as orders_router
from app.api.retell import router as retell_router
from app.db.session import engine

PRODUCTION = os.getenv("APP_ENV", "development").lower() == "production"
logger = logging.getLogger("app.http")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False


def validate_production_config() -> None:
    if not PRODUCTION:
        return

    for name in ("API_KEY", "POSTGRES_PASSWORD"):
        secret = os.getenv(name, "")
        if (
            len(secret) < 32
            or secret.startswith("cambiar_por_")
        ):
            raise RuntimeError(
                f"{name} must be configured with at least 32 characters in production"
            )

    retell_secret = os.getenv("RETELL_API_KEY", "")
    if retell_secret and (
        len(retell_secret) < 32
        or retell_secret.startswith("cambiar_por_")
    ):
        raise RuntimeError(
            "RETELL_API_KEY must contain at least 32 characters in production"
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_production_config()
    yield


def safe_route_template(path: str) -> str:
    fixed_routes = {
        "/": "/",
        "/health": "/health",
        "/orders": "/orders",
        "/integrations/retell/orders": "/integrations/retell/orders",
    }
    if path in fixed_routes:
        return fixed_routes[path]

    parts = path.strip("/").split("/")
    if len(parts) in (2, 3) and parts[0] == "orders":
        try:
            UUID(parts[1])
        except ValueError:
            return "unmatched"

        if len(parts) == 2:
            return "/orders/{order_id}"
        if parts[2] == "status":
            return "/orders/{order_id}/status"

    return "unmatched"


class RequestContextMiddleware:
    """Log request metadata without logging order data or credentials."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid4())
        started = time.perf_counter()
        status_code = 500

        async def send_with_context(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.extend(
                    [
                        (b"x-request-id", request_id.encode("ascii")),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                    ]
                )
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_context)
        finally:
            logger.info(
                json.dumps(
                    {
                        "event": "http_request",
                        "request_id": request_id,
                        "method": scope.get("method", ""),
                        "route": safe_route_template(scope.get("path", "")),
                        "status_code": status_code,
                        "duration_ms": round(
                            (time.perf_counter() - started) * 1000,
                            2,
                        ),
                    },
                    separators=(",", ":"),
                )
            )

app = FastAPI(
    title="BDP AI Phone Orders",
    description="API para gestionar pedidos telefónicos de restaurantes",
    version="0.1.0",
    docs_url=None if PRODUCTION else "/docs",
    redoc_url=None if PRODUCTION else "/redoc",
    openapi_url=None if PRODUCTION else "/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(RequestContextMiddleware)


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
