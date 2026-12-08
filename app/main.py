import json
import logging
import os
import time
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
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

    api_key = os.getenv("API_KEY", "")
    if len(api_key) < 32 or api_key.startswith("cambiar_por_"):
        raise RuntimeError(
            "API_KEY must be configured with at least 32 characters in production"
        )

    database_url = os.getenv("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured in production")
    try:
        parsed_database_url = make_url(database_url)
    except ArgumentError as exc:
        raise RuntimeError(
            "DATABASE_URL must be a valid PostgreSQL URL in production"
        ) from exc

    if not (parsed_database_url.drivername or "").startswith("postgresql"):
        raise RuntimeError("DATABASE_URL must use PostgreSQL in production")
    if not parsed_database_url.host:
        raise RuntimeError("DATABASE_URL must specify a PostgreSQL host in production")

    if parsed_database_url.password and (
        len(parsed_database_url.password) < 32
        or parsed_database_url.password.startswith("cambiar_por_")
    ):
        raise RuntimeError(
            "The DATABASE_URL password must contain at least 32 characters in production"
        )

    local_database_hosts = {"db", "localhost", "127.0.0.1", "::1"}
    if (
        parsed_database_url.host not in local_database_hosts
        and parsed_database_url.query.get("sslmode") != "verify-full"
    ):
        raise RuntimeError(
            "Remote PostgreSQL connections must set sslmode=verify-full in production"
        )

    if os.getenv("DATABASE_HOST"):
        database_password = os.getenv("POSTGRES_PASSWORD", "")
        if (
            len(database_password) < 32
            or database_password.startswith("cambiar_por_")
        ):
            raise RuntimeError(
                "POSTGRES_PASSWORD must contain at least 32 characters when DATABASE_HOST is configured"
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
