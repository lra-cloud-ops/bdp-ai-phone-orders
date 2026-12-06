import json

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.integrations.retell import verify_retell_signature

router = APIRouter(prefix="/integrations/retell", tags=["Retell AI"])


@router.post("/webhook", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def receive_retell_webhook(request: Request) -> None:
    """Verify Retell requests; event persistence and tenant mapping are pending."""
    settings = get_settings()
    if (
        settings.retell_api_key is None
        or not settings.retell_api_key.get_secret_value()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retell webhook key is not configured",
        )

    raw_body = await request.body()
    signature = request.headers.get("X-Retell-Signature", "")
    if not verify_retell_signature(
        raw_body,
        signature,
        settings.retell_api_key.get_secret_value(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Retell signature",
        )

    try:
        payload = json.loads(raw_body)
        if not isinstance(payload.get("event"), str) or not isinstance(
            payload.get("call"), dict
        ):
            raise TypeError
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed Retell event",
        ) from None

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=(
            "Retell event persistence, tenant routing, and order extraction "
            "are not configured"
        ),
    )
