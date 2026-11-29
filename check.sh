#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

PASS=0
FAIL=0

green() { echo -e "\033[32m$1\033[0m"; }
red() { echo -e "\033[31m$1\033[0m"; }
blue() { echo -e "\033[34m$1\033[0m"; }

run_check() {
    local description="$1"
    shift

    echo
    blue ">>> $description"

    if "$@"; then
        green "PASS: $description"
        ((PASS+=1))
    else
        red "FAIL: $description"
        ((FAIL+=1))
    fi
}

echo "=========================================="
echo "       BDP AI PHONE ORDERS"
echo "       PROJECT HEALTH CHECK"
echo "=========================================="

# 1. Python
run_check "Python disponible" python3 --version

# 2. Entorno virtual
if [[ -f ".venv/bin/activate" ]]; then
    source .venv/bin/activate
    run_check "Entorno virtual activo" python --version
else
    red "FAIL: No existe .venv. Ejecuta ./start.sh primero."
    exit 1
fi

# 3. Docker
run_check "Docker disponible" docker info
run_check "Docker Compose disponible" docker compose version

# 4. PostgreSQL
run_check "Contenedor PostgreSQL activo" \
    docker compose exec -T db pg_isready -U bdp_app -d bdp_orders

# 5. Consulta real PostgreSQL
run_check "Conexión PostgreSQL SELECT 1" \
    python -c "from sqlalchemy import create_engine,text; from app.db.session import DATABASE_URL; e=create_engine(DATABASE_URL); assert e.connect().execute(text('SELECT 1')).scalar()==1; e.dispose(); print('PostgreSQL conectado')"

# 6. Tabla orders
run_check "Tabla orders disponible" \
    docker compose exec -T db psql -U bdp_app -d bdp_orders -Atc \
    "SELECT to_regclass('public.orders') IS NOT NULL;"

# 7. Contar pedidos
blue ">>> Número de pedidos almacenados"
docker compose exec -T db psql -U bdp_app -d bdp_orders -c \
    "SELECT COUNT(*) AS total_pedidos FROM orders;" || {
        red "No se pudo consultar el número de pedidos."
        ((FAIL+=1))
    }

# 8. API FastAPI
run_check "FastAPI responde en /health" \
    curl --fail --silent --show-error http://localhost:8000/health

# 9. Pytest
run_check "Pruebas automáticas Pytest" pytest -v

# 10. Ruff
run_check "Análisis de código Ruff" ruff check app tests

# 11. Git
echo
blue ">>> Estado del repositorio Git"
git status --short --branch || {
    red "No se pudo consultar Git."
    ((FAIL+=1))
}

# Resultado
echo
echo "=========================================="
echo "             RESULTADOS"
echo "=========================================="
green "Comprobaciones correctas: $PASS"
red "Comprobaciones fallidas:  $FAIL"

if (( FAIL > 0 )); then
    red "EL PROYECTO NECESITA ATENCIÓN."
    exit 1
fi

green "TODAS LAS COMPROBACIONES HAN FINALIZADO CORRECTAMENTE."
exit 0
