#!/usr/bin/env bash

set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

APP_HOST="${APP_HOST:-0.0.0.0}"
APP_PORT="${APP_PORT:-8000}"

log() {
    echo
    echo "[$(date '+%H:%M:%S')] $1"
}

fail() {
    echo
    echo "[ERROR] $1" >&2
    exit 1
}

echo "=========================================="
echo "       BDP AI PHONE ORDERS"
echo "       PROJECT STARTUP"
echo "=========================================="

# 1. Comprobar herramientas
log "Comprobando herramientas del sistema..."

command -v python3 >/dev/null 2>&1 || fail "Python 3 no está instalado."
command -v docker >/dev/null 2>&1 || fail "Docker no está instalado."

docker compose version >/dev/null 2>&1 || \
    fail "Docker Compose no está disponible."

# 2. Comprobar configuración
log "Comprobando configuración..."

[[ -f .env ]] || fail "No existe el archivo .env."

grep -Eq '^[[:space:]]*POSTGRES_PASSWORD[[:space:]]*=[[:space:]]*[^[:space:]#]' .env || \
    fail "POSTGRES_PASSWORD no está configurada en .env."

grep -Eq '^[[:space:]]*DATABASE_URL[[:space:]]*=[[:space:]]*[^[:space:]#]' .env || \
    fail "DATABASE_URL no está configurada en .env."

# 3. Crear entorno virtual
log "Preparando entorno virtual..."

if [[ ! -d .venv ]]; then
    python3 -m venv .venv
fi

source .venv/bin/activate

# 4. Instalar dependencias
log "Instalando dependencias..."

python -m pip install --upgrade pip
python -m pip install -e ".[dev]" python-dotenv

# 5. Iniciar PostgreSQL
log "Iniciando PostgreSQL..."

docker compose up -d db

# 6. Esperar a que PostgreSQL esté disponible
log "Esperando disponibilidad de PostgreSQL..."

DB_READY=false

for attempt in $(seq 1 30); do
    if docker compose exec -T db \
        pg_isready -U bdp_app -d bdp_orders >/dev/null 2>&1; then
        DB_READY=true
        break
    fi

    sleep 2
done

[[ "$DB_READY" == "true" ]] || \
    fail "PostgreSQL no ha respondido después de 60 segundos."

log "PostgreSQL está disponible."

# 7. Comprobar puerto
if command -v ss >/dev/null 2>&1; then
    if ss -ltn | grep -q ":${APP_PORT} "; then
        fail "El puerto ${APP_PORT} ya está ocupado."
    fi
fi

# 8. Iniciar FastAPI
log "Iniciando FastAPI..."

echo
echo "=========================================="
echo " API:      http://localhost:${APP_PORT}"
echo " DOCS:     http://localhost:${APP_PORT}/docs"
echo " HEALTH:   http://localhost:${APP_PORT}/health"
echo "=========================================="
echo
echo "Presiona CTRL+C para detener FastAPI."
echo "PostgreSQL permanecerá activo."
echo

exec python -m uvicorn app.main:app \
    --host "$APP_HOST" \
    --port "$APP_PORT" \
    --reload
