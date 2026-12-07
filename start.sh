#!/usr/bin/env bash
set -Eeuo pipefail

# ============================================================
# BDP AI PHONE ORDERS
# Script de inicio del proyecto
# ============================================================

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

APP_HOST="${APP_HOST:-127.0.0.1}"
APP_PORT="${APP_PORT:-8000}"
APP_ENV="${APP_ENV:-development}"

# ------------------------------------------------------------
# Funciones auxiliares
# ------------------------------------------------------------

log() {
    printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$1"
}

fail() {
    printf '\n[ERROR] %s\n' "$1" >&2
    exit 1
}

# ------------------------------------------------------------
# 1. Comprobar herramientas
# ------------------------------------------------------------

echo "=========================================="
echo "       BDP AI PHONE ORDERS"
echo "       PROJECT STARTUP"
echo "=========================================="

log "Comprobando herramientas del sistema..."

command -v uv >/dev/null 2>&1 || fail "uv no está instalado."
command -v docker >/dev/null 2>&1 || fail "Docker no está instalado."

docker compose version >/dev/null 2>&1 \
    || fail "Docker Compose no está disponible."

# ------------------------------------------------------------
# 2. Comprobar archivos de configuración
# ------------------------------------------------------------

log "Comprobando archivos del proyecto..."

[[ -f ".env" ]] || fail "No existe el archivo .env."
[[ -f "uv.lock" ]] || fail "No existe el archivo uv.lock."

# ------------------------------------------------------------
# 3. Sincronizar dependencias
# ------------------------------------------------------------

log "Sincronizando dependencias con uv..."

uv sync --locked --extra dev \
    || fail "No se pudieron sincronizar las dependencias."

# ------------------------------------------------------------
# 4. Validar variables de entorno
# ------------------------------------------------------------

log "Validando configuración..."

uv run --locked python -c '
import os
from pathlib import Path
from dotenv import load_dotenv

env_file = Path(".env").resolve()

load_dotenv(env_file, override=False)

required = (
    "DATABASE_URL",
    "API_KEY",
)

missing = [
    key for key in required
    if not os.getenv(key)
]

if missing:
    raise SystemExit(
        "Faltan variables obligatorias en .env: "
        + ", ".join(missing)
    )

print("Configuración validada correctamente.")

if not os.getenv("RETELL_API_KEY"):
    print(
        "Aviso: RETELL_API_KEY no está configurada; "
        "la integración Retell responderá 503."
    )
' || fail "La configuración del proyecto no es válida."

# ------------------------------------------------------------
# 5. Iniciar PostgreSQL
# ------------------------------------------------------------

log "Iniciando PostgreSQL..."

docker compose up -d db \
    || fail "No se pudo iniciar PostgreSQL."

# ------------------------------------------------------------
# 6. Esperar disponibilidad de PostgreSQL
# ------------------------------------------------------------

log "Esperando disponibilidad de PostgreSQL..."

DB_READY=false

for attempt in $(seq 1 30); do

    if docker compose exec -T db \
        pg_isready -U bdp_app -d bdp_orders \
        >/dev/null 2>&1; then

        DB_READY=true
        break
    fi

    sleep 2
done

[[ "$DB_READY" == "true" ]] \
    || fail "PostgreSQL no respondió después de 60 segundos."

log "PostgreSQL está disponible."

# ------------------------------------------------------------
# 7. Aplicar migraciones de base de datos
# ------------------------------------------------------------

log "Aplicando migraciones de base de datos..."

uv run --locked alembic upgrade head \
    || fail "No se pudieron aplicar las migraciones de base de datos."

# ------------------------------------------------------------
# 8. Comprobar puerto de FastAPI
# ------------------------------------------------------------

log "Comprobando puerto ${APP_PORT}..."

if command -v ss >/dev/null 2>&1; then

    if ss -H -ltn | awk \
        -v port=":${APP_PORT}" \
        '$4 ~ (port "$") { found=1 } END { exit !found }'; then

        fail "El puerto ${APP_PORT} ya está ocupado."
    fi

fi

# ------------------------------------------------------------
# 9. Iniciar FastAPI
# ------------------------------------------------------------

log "Iniciando BDP AI Phone Orders..."

echo
echo "=========================================="
echo " API:      http://localhost:${APP_PORT}"
echo " DOCS:     http://localhost:${APP_PORT}/docs"
echo " HEALTH:   http://localhost:${APP_PORT}/health"
echo " ENV:      ${APP_ENV}"
echo "=========================================="

echo
echo "Presiona CTRL+C para detener FastAPI."
echo "PostgreSQL permanecerá activo."
echo

if [[ "$APP_ENV" == "production" ]]; then

    exec uv run --locked uvicorn app.main:app \
        --host "$APP_HOST" \
        --port "$APP_PORT"

else

    exec uv run --locked uvicorn app.main:app \
        --host "$APP_HOST" \
        --port "$APP_PORT" \
        --reload

fi
