import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Header, HTTPException, status

# Cargar siempre el .env situado en la raíz del proyecto.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=False)


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    expected_api_key = os.getenv("API_KEY")

    if not expected_api_key or expected_api_key.startswith("cambiar_por_"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Autenticación de API no configurada",
        )

    if not x_api_key or not hmac.compare_digest(
        x_api_key,
        expected_api_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key inválida o ausente",
        )
