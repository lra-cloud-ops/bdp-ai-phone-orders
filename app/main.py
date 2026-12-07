import hmac
import json
import logging
import re
import time
from collections import Counter, defaultdict
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.api.orders import router as orders_router
from app.api.restaurants import router as restaurants_router
from app.api.retell import router as retell_router
from app.core.config import get_settings
from app.core.middleware import RequestBodyLimitMiddleware
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    hash_api_key,
    verify_platform_admin,
    verify_platform_bootstrap,
)
from app.core.version import APP_VERSION, REQUIRED_SCHEMA_REVISION
from app.db.session import SessionLocal, engine
from app.models.restaurant import AdminAuditEvent, PlatformAdminCredential

logger = logging.getLogger("bdp.api")
REQUEST_COUNTS: Counter[tuple[str, int]] = Counter()
REQUEST_SECONDS: defaultdict[str, float] = defaultdict(float)
CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class StructuredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        for key in (
            "correlation_id",
            "method",
            "route",
            "status_code",
            "duration_seconds",
        ):
            if hasattr(record, key):
                fields[key] = getattr(record, key)
        return json.dumps(fields, ensure_ascii=False, separators=(",", ":"))


if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredFormatter())
    logger.addHandler(handler)
    logger.propagate = False

app = FastAPI(
    title="BDP AI Phone Orders",
    description="API para gestionar pedidos telefónicos de restaurantes",
    version=APP_VERSION,
)
app.add_middleware(
    RequestBodyLimitMiddleware,
    max_bytes=get_settings().max_request_body_bytes,
)


@app.middleware("http")
async def protect_request_rate(request: Request, call_next):
    if request.url.path != "/health":
        peer = request.client.host if request.client else "unknown"

        def consume_ip_quota():
            factory = (
                getattr(request.app.state, "rate_limit_session_factory", None)
                or SessionLocal
            )
            with factory() as session:
                enforce_rate_limit(
                    session,
                    "ip",
                    peer,
                    get_settings().rate_limit_ip_per_minute,
                )

        try:
            await run_in_threadpool(consume_ip_quota)
        except HTTPException as exc:
            return JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
                headers=exc.headers,
            )
        except SQLAlchemyError:
            logger.error("rate_limit_unavailable")
            return JSONResponse(
                {"detail": "Request protection is temporarily unavailable"},
                status_code=503,
            )

    return await call_next(request)


@app.middleware("http")
async def request_context(request: Request, call_next) -> Response:
    supplied_id = request.headers.get("X-Correlation-ID", "")
    correlation_id = (
        supplied_id
        if CORRELATION_ID_RE.fullmatch(supplied_id)
        else str(uuid4())
    )
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.error("request_failed", extra={"correlation_id": correlation_id})
        raise
    duration = time.perf_counter() - started
    route = request.scope.get("route")
    route_name = getattr(route, "path", "unmatched")
    if request.url.path.startswith("/admin/"):
        resource_id = next(
            (
                str(request.path_params[name])
                for name in (
                    "restaurant_id",
                    "credential_id",
                    "operator_id",
                )
                if name in request.path_params
            ),
            None,
        )

        def persist_admin_audit():
            factory = (
                getattr(request.app.state, "audit_session_factory", None)
                or SessionLocal
            )
            with factory() as session:
                api_key = request.headers.get("X-API-Key", "")
                settings = get_settings()
                bootstrap_key = (
                    settings.admin_api_key.get_secret_value()
                    if settings.admin_api_key
                    else ""
                )
                actor_id = (
                    "bootstrap-admin"
                    if bootstrap_key
                    and hmac.compare_digest(api_key, bootstrap_key)
                    else None
                )
                if api_key and actor_id is None:
                    credential = session.scalar(
                        select(PlatformAdminCredential).where(
                            PlatformAdminCredential.key_hash == hash_api_key(api_key),
                            PlatformAdminCredential.revoked_at.is_(None),
                        )
                    )
                    actor_id = credential.actor_id if credential else None
                session.add(
                    AdminAuditEvent(
                        actor_id=actor_id or "unauthenticated",
                        operation=f"{request.method} {route_name}",
                        resource_id=resource_id,
                        outcome="success" if response.status_code < 400 else "failure",
                    )
                )
                session.commit()

        try:
            await run_in_threadpool(persist_admin_audit)
        except SQLAlchemyError:
            logger.error("admin_audit_persist_failed")
    REQUEST_COUNTS[(route_name, response.status_code)] += 1
    REQUEST_SECONDS[route_name] += duration
    response.headers["X-Correlation-ID"] = correlation_id
    logger.info(
        "request_complete",
        extra={
            "correlation_id": correlation_id,
            "method": request.method,
            "route": route_name,
            "status_code": response.status_code,
            "duration_seconds": round(duration, 6),
        },
    )
    return response


@app.get("/")
def root():
    return {
        "project": "BDP AI Phone Orders",
        "status": "running",
        "version": APP_VERSION,
    }


@app.get("/version", tags=["Operations"])
def version():
    return {"version": APP_VERSION, "required_schema": REQUIRED_SCHEMA_REVISION}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/ready", tags=["Operations"])
def readiness(
    _: object = Depends(verify_platform_bootstrap),
):
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            schema_revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one_or_none()
    except SQLAlchemyError:
        logger.error("readiness_check_failed")
        return Response(
            content='{"status":"not_ready"}',
            status_code=503,
            media_type="application/json",
        )
    if schema_revision != REQUIRED_SCHEMA_REVISION:
        return Response(
            content='{"status":"schema_incompatible"}',
            status_code=503,
            media_type="application/json",
        )
    return {"status": "ready"}


@app.get("/metrics", tags=["Operations"], include_in_schema=False)
def metrics(
    _: object = Depends(verify_platform_admin),
):
    rows = ["# TYPE bdp_http_requests_total counter"]
    for (route_name, status_code), count in sorted(REQUEST_COUNTS.items()):
        escaped = route_name.replace('\\', '\\\\').replace('"', '\\"')
        rows.append(
            f'bdp_http_requests_total{{route="{escaped}",status="{status_code}"}} {count}'
        )
    rows.append("# TYPE bdp_http_request_duration_seconds_sum counter")
    for route_name, duration in sorted(REQUEST_SECONDS.items()):
        escaped = route_name.replace('\\', '\\\\').replace('"', '\\"')
        rows.append(
            f'bdp_http_request_duration_seconds_sum{{route="{escaped}"}} {duration:.6f}'
        )
    return Response(
        content="\n".join(rows) + "\n",
        media_type="text/plain; version=0.0.4",
    )


app.include_router(orders_router)
app.include_router(restaurants_router)

app.include_router(retell_router)
