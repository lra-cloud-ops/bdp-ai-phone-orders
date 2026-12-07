import hashlib
import hmac
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import enforce_tenant_limit
from app.db.session import get_db
from app.models.restaurant import (
    PlatformAdminCredential,
    Restaurant,
    RestaurantCredential,
)

ROLE_PERMISSIONS = {
    "restaurant_admin": frozenset(
        {"orders:create", "orders:read", "orders:update", "restaurant:read"}
    ),
    "restaurant_operator": frozenset(
        {"orders:create", "orders:read", "orders:update"}
    ),
}


@dataclass(frozen=True)
class Principal:
    restaurant_id: str | None
    role: str
    permissions: frozenset[str]
    actor_id: str | None = None


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Principal:
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key inválida o ausente",
        )

    credential = db.scalar(
        select(RestaurantCredential)
        .join(Restaurant)
        .where(
            RestaurantCredential.key_hash == hash_api_key(x_api_key),
            RestaurantCredential.revoked_at.is_(None),
            Restaurant.is_active.is_(True),
        )
    )
    if credential is not None:
        return Principal(
            restaurant_id=credential.restaurant_id,
            role=credential.role,
            permissions=ROLE_PERMISSIONS[credential.role],
        )

    settings = get_settings()
    legacy_key = settings.api_key.get_secret_value() if settings.api_key else None
    if legacy_key and hmac.compare_digest(x_api_key, legacy_key):
        default_restaurant = db.get(Restaurant, "default")
        if default_restaurant is not None and default_restaurant.is_active:
            return Principal(
                restaurant_id="default",
                role="restaurant_admin",
                permissions=ROLE_PERMISSIONS["restaurant_admin"],
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="API key inválida o ausente",
    )


def require_permission(permission: str):
    def authorize(
        principal: Principal = Depends(verify_api_key),
        db: Session = Depends(get_db),
    ) -> Principal:
        if permission not in principal.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permiso insuficiente",
            )
        enforce_tenant_limit(db, principal.restaurant_id)
        return principal

    return authorize


def verify_platform_admin(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Principal:
    if x_api_key:
        credential = db.scalar(
            select(PlatformAdminCredential).where(
                PlatformAdminCredential.key_hash == hash_api_key(x_api_key),
                PlatformAdminCredential.revoked_at.is_(None),
            )
        )
        if credential is not None:
            request.state.admin_actor_id = credential.actor_id
            return Principal(
                restaurant_id=None,
                role="platform_admin",
                permissions=frozenset({"restaurants:manage", "credentials:manage"}),
                actor_id=credential.actor_id,
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credencial administrativa inválida o ausente",
    )


def verify_platform_bootstrap(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> Principal:
    configured_key = get_settings().admin_api_key
    if (
        configured_key is None
        or not x_api_key
        or not hmac.compare_digest(x_api_key, configured_key.get_secret_value())
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial administrativa inválida o ausente",
        )
    request.state.admin_actor_id = "bootstrap-admin"
    return Principal(
        restaurant_id=None,
        role="platform_bootstrap",
        permissions=frozenset({"restaurants:manage", "credentials:manage"}),
        actor_id="bootstrap-admin",
    )
