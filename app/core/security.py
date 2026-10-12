import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Header, HTTPException, status

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def verify_api_key(
    x_api_key: str | None = Header(default=None),
) -> None:
    expected_api_key = os.getenv("API_KEY")

    if not expected_api_key:
        raise RuntimeError("API_KEY no está configurada")

    if not x_api_key or not hmac.compare_digest(
        x_api_key,
        expected_api_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key inválida o ausente",
        )
