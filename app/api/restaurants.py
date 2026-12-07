import hmac
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    Principal,
    hash_api_key,
    require_permission,
    verify_platform_admin,
    verify_platform_bootstrap,
)
from app.db.session import get_db
from app.models.restaurant import (
    PlatformAdminCredential,
    Restaurant,
    RestaurantCredential,
)
from app.schemas.restaurant import (
    PlatformAdminCreate,
    ProvisionedCredential,
    ProvisionedPlatformAdmin,
    ProvisionedRestaurant,
    RestaurantCreate,
    RestaurantCredentialCreate,
    RestaurantResponse,
)

router = APIRouter(tags=["Restaurants"])


@router.post(
    "/admin/operators",
    response_model=ProvisionedPlatformAdmin,
    status_code=status.HTTP_201_CREATED,
)
def create_platform_operator(
    payload: PlatformAdminCreate,
    _: Principal = Depends(verify_platform_bootstrap),
    db: Session = Depends(get_db),
) -> ProvisionedPlatformAdmin:
    api_key = _new_api_key()
    db.add(
        PlatformAdminCredential(
            actor_id=payload.operator_id,
            key_hash=hash_api_key(api_key),
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="El operador ya existe"
        ) from None
    return ProvisionedPlatformAdmin(operator_id=payload.operator_id, api_key=api_key)


@router.post(
    "/admin/operators/{operator_id}/rotate",
    response_model=ProvisionedPlatformAdmin,
)
def rotate_platform_operator(
    operator_id: str,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> ProvisionedPlatformAdmin:
    credential = db.scalar(
        select(PlatformAdminCredential)
        .where(PlatformAdminCredential.actor_id == operator_id)
        .with_for_update()
    )
    if credential is None or credential.revoked_at is not None:
        raise HTTPException(status_code=404, detail="Operador no encontrado")
    api_key = _new_api_key()
    credential.key_hash = hash_api_key(api_key)
    credential.created_at = datetime.now(UTC)
    db.commit()
    return ProvisionedPlatformAdmin(operator_id=operator_id, api_key=api_key)


@router.delete(
    "/admin/operators/{operator_id}", status_code=status.HTTP_204_NO_CONTENT
)
def revoke_platform_operator(
    operator_id: str,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> None:
    # Lock active credentials in stable order so concurrent revocations cannot
    # both observe themselves as non-final operators.
    active_credentials = db.scalars(
        select(PlatformAdminCredential)
        .where(PlatformAdminCredential.revoked_at.is_(None))
        .order_by(PlatformAdminCredential.id)
        .with_for_update()
    ).all()
    credential = next(
        (item for item in active_credentials if item.actor_id == operator_id), None
    )
    if credential is None:
        raise HTTPException(status_code=404, detail="Operador no encontrado")
    if len(active_credentials) <= 1:
        raise HTTPException(
            status_code=409,
            detail="No se puede revocar el último operador activo",
        )
    credential.revoked_at = datetime.now(UTC)
    db.commit()


def _new_api_key() -> str:
    settings = get_settings()
    reserved = {
        value.get_secret_value()
        for value in (settings.api_key, settings.admin_api_key)
        if value is not None
    }
    key = secrets.token_urlsafe(32)
    while any(hmac.compare_digest(key, reserved_key) for reserved_key in reserved):
        key = secrets.token_urlsafe(32)
    return key


def _active_admin_count(db: Session, restaurant_id: str) -> int:
    return db.scalar(
        select(func.count(RestaurantCredential.id))
        .where(
            RestaurantCredential.restaurant_id == restaurant_id,
            RestaurantCredential.role == "restaurant_admin",
            RestaurantCredential.revoked_at.is_(None),
        )
    )


@router.get("/restaurants/me", response_model=RestaurantResponse)
def get_my_restaurant(
    principal: Principal = Depends(require_permission("restaurant:read")),
    db: Session = Depends(get_db),
) -> RestaurantResponse:
    restaurant = db.get(Restaurant, principal.restaurant_id)
    if restaurant is None or not restaurant.is_active:
        raise HTTPException(status_code=404, detail="Restaurante no encontrado")
    return RestaurantResponse.model_validate(restaurant)


@router.post(
    "/admin/restaurants",
    response_model=ProvisionedRestaurant,
    status_code=status.HTTP_201_CREATED,
)
def create_restaurant(
    payload: RestaurantCreate,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> ProvisionedRestaurant:
    if payload.restaurant_id == "default":
        raise HTTPException(status_code=409, detail="El identificador está reservado")

    api_key = _new_api_key()
    restaurant = Restaurant(
        id=payload.restaurant_id,
        name=payload.name,
        phone_number=payload.phone_number,
        retell_agent_id=payload.retell_agent_id,
        monthly_order_limit=payload.monthly_order_limit,
        is_active=True,
    )
    credential = RestaurantCredential(
        restaurant=restaurant,
        key_hash=hash_api_key(api_key),
        role="restaurant_admin",
    )
    db.add_all([restaurant, credential])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="El identificador del restaurante ya existe"
        ) from None

    return ProvisionedRestaurant(
        restaurant=RestaurantResponse.model_validate(restaurant),
        credential_id=credential.id,
        role=credential.role,
        api_key=api_key,
    )


@router.get("/admin/restaurants", response_model=list[RestaurantResponse])
def list_restaurants(
    _: Principal = Depends(verify_platform_admin),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[RestaurantResponse]:
    restaurants = db.scalars(
        select(Restaurant).order_by(Restaurant.id).limit(limit).offset(offset)
    ).all()
    return [RestaurantResponse.model_validate(item) for item in restaurants]


@router.post(
    "/admin/restaurants/{restaurant_id}/credentials",
    response_model=ProvisionedCredential,
    status_code=status.HTTP_201_CREATED,
)
def create_credential(
    restaurant_id: str,
    payload: RestaurantCredentialCreate,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> ProvisionedCredential:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None or not restaurant.is_active:
        raise HTTPException(status_code=404, detail="Restaurante no encontrado")
    api_key = _new_api_key()
    credential = RestaurantCredential(
        restaurant_id=restaurant_id,
        key_hash=hash_api_key(api_key),
        role=payload.role,
    )
    db.add(credential)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo crear la credencial") from None
    return ProvisionedCredential(
        credential_id=credential.id,
        restaurant_id=restaurant_id,
        role=credential.role,
        api_key=api_key,
    )


@router.post(
    "/admin/credentials/{credential_id}/rotate",
    response_model=ProvisionedCredential,
)
def rotate_credential(
    credential_id: str,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> ProvisionedCredential:
    old_credential = db.scalar(
        select(RestaurantCredential)
        .where(RestaurantCredential.id == credential_id)
        .with_for_update()
    )
    if old_credential is None or old_credential.revoked_at is not None:
        raise HTTPException(status_code=404, detail="Credencial no encontrada")

    api_key = _new_api_key()
    replacement = RestaurantCredential(
        restaurant_id=old_credential.restaurant_id,
        key_hash=hash_api_key(api_key),
        role=old_credential.role,
    )
    old_credential.revoked_at = datetime.now(UTC)
    db.add(replacement)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo rotar la credencial") from None

    return ProvisionedCredential(
        credential_id=replacement.id,
        restaurant_id=replacement.restaurant_id,
        role=replacement.role,
        api_key=api_key,
    )


@router.delete(
    "/admin/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT
)
def revoke_credential(
    credential_id: str,
    _: Principal = Depends(verify_platform_admin),
    db: Session = Depends(get_db),
) -> None:
    credential = db.get(RestaurantCredential, credential_id)
    if credential is None or credential.revoked_at is not None:
        raise HTTPException(status_code=404, detail="Credencial no encontrada")
    db.scalar(
        select(Restaurant)
        .where(Restaurant.id == credential.restaurant_id)
        .with_for_update()
    )
    if credential.role == "restaurant_admin" and _active_admin_count(
        db, credential.restaurant_id
    ) <= 1:
        raise HTTPException(
            status_code=409,
            detail="No se puede revocar la última credencial administrativa activa",
        )
    credential.revoked_at = datetime.now(UTC)
    db.commit()
