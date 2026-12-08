import hashlib
import hmac
import os
import re
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

router = APIRouter(
    prefix="/integrations/retell",
    tags=["Retell AI"],
)

SIGNATURE_PATTERN = re.compile(r"v=(\d+),d=([0-9a-f]{64})")
SIGNATURE_TOLERANCE_MS = 5 * 60 * 1000


def verify_retell_signature(raw_body: bytes, signature: str, api_key: str) -> bool:
    """Verify Retell's HMAC-SHA256 signature and reject stale deliveries."""
    match = SIGNATURE_PATTERN.fullmatch(signature)
    if match is None:
        return False

    timestamp, digest = match.groups()
    try:
        timestamp_ms = int(timestamp)
    except ValueError:
        return False

    now_ms = int(time.time() * 1000)
    if abs(now_ms - timestamp_ms) > SIGNATURE_TOLERANCE_MS:
        return False

    expected = hmac.new(
        api_key.encode("utf-8"),
        raw_body + timestamp.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, digest)


async def verify_retell_webhook(
    request: Request,
    x_retell_signature: str | None = Header(default=None, alias="X-Retell-Signature"),
) -> None:
    api_key = os.getenv("RETELL_API_KEY", "")
    if not api_key or api_key.startswith("cambiar_por_"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Autenticación de Retell no configurada",
        )

    raw_body = await request.body()
    if not x_retell_signature or not verify_retell_signature(
        raw_body,
        x_retell_signature,
        api_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firma de Retell inválida",
        )


@router.post(
    "/orders",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
    dependencies=[Depends(verify_retell_webhook)],
)
async def receive_retell_order() -> None:
    """Fail closed until the real Retell event to order mapping is specified."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="La integración de pedidos Retell todavía no está implementada",
    )
