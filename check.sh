#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

PASS=0
FAIL=0

green() { printf '\033[32m%s\033[0m\n' "$1"; }
red() { printf '\033[31m%s\033[0m\n' "$1"; }
blue() { printf '\033[34m%s\033[0m\n' "$1"; }

run_check() {
    local description="$1"
    shift

    printf '\n>>> %s\n' "$description"

    if "$@"; then
        green "PASS: $description"
        ((PASS+=1))
    else
        red "FAIL: $description"
        ((FAIL+=1))
    fi
}

check_orders_table() {
    local result

    result="$(
        docker compose exec -T db \
            psql -U bdp_app -d bdp_orders \
            -v ON_ERROR_STOP=1 -Atc \
            "SELECT CASE
                WHEN to_regclass('public.orders') IS NOT NULL
                THEN 'OK'
                ELSE 'MISSING'
            END;"
    )" || return 1

    [[ "$result" == "OK" ]]
}

check_database_connection() {
    uv run python -c '
from sqlalchemy import create_engine, text
from app.db.session import DATABASE_URL

engine = create_engine(DATABASE_URL)

try:
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar()
        assert result == 1
        print("PostgreSQL conectado correctamente")
finally:
    engine.dispose()
'
}

echo "=========================================="
echo "       BDP AI PHONE ORDERS"
echo "       PROJECT HEALTH CHECK"
echo "=========================================="

# 1. Herramientas del sistema
run_check "Python del sistema disponible" python3 --version
run_check "uv disponible" uv --version
run_check "Docker disponible" docker info
run_check "Docker Compose disponible" docker compose version

# 2. Archivos de configuración
run_check "Archivo .env disponible" test -f .env
run_check "Archivo uv.lock disponible" test -f uv.lock

# 3. Dependencias y Python del proyecto
run_check "Dependencias sincronizadas" uv sync --locked --extra dev
run_check "Python del proyecto" uv run python --version

# 4. PostgreSQL
run_check "Contenedor PostgreSQL disponible" \
    docker compose exec -T db pg_isready -U bdp_app -d bdp_orders

# 5. Conexión real a PostgreSQL
run_check "Conexión PostgreSQL SELECT 1" check_database_connection

# 6. Tabla orders
run_check "Tabla orders disponible" check_orders_table

# 7. Número de pedidos almacenados
printf '\n>>> Número de pedidos almacenados\n'

if docker compose exec -T db \
    psql -U bdp_app -d bdp_orders \
    -v ON_ERROR_STOP=1 \
    -c "SELECT COUNT(*) AS total_pedidos FROM orders;"; then
    ((PASS+=1))
    green "PASS: Consulta de pedidos"
else
    ((FAIL+=1))
    red "FAIL: Consulta de pedidos"
fi

# 8. API FastAPI
run_check "FastAPI responde en /health" \
    curl --fail --silent --show-error \
    http://localhost:8000/health

# 9. Compilación Python
run_check "Compilación de módulos Python" \
    uv run python -m compileall -q app

# 10. Pruebas automáticas
run_check "Pruebas automáticas Pytest" \
    uv run pytest -v

# 11. Análisis estático Ruff
run_check "Análisis de código Ruff" \
    uv run ruff check app tests

# 12. Integridad Git
run_check "Repositorio Git disponible" \
    git rev-parse --is-inside-work-tree

printf '\n>>> Estado del repositorio Git\n'
git status --short --branch || true

# 13. Resultado final
echo
echo "=========================================="
echo "             RESULTADOS"
echo "=========================================="

green "Comprobaciones correctas: $PASS"
red "Comprobaciones fallidas:  $FAIL"

echo "=========================================="

if (( FAIL > 0 )); then
    red "EL PROYECTO NECESITA ATENCIÓN."
    exit 1
fi

green "TODAS LAS COMPROBACIONES HAN FINALIZADO CORRECTAMENTE."
exit 0
