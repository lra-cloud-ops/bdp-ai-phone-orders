# BDP AI Phone Orders

API FastAPI para recibir y gestionar pedidos telefónicos de restaurantes. La
persistencia usa PostgreSQL y SQLAlchemy; Alembic gestiona el esquema.

## Inicio rápido

Requisitos: Python 3.12+, `uv` y Docker con Docker Compose.

```bash
cp .env.example .env
# Edita .env y usa secretos propios; la contraseña de DATABASE_URL debe
# coincidir con POSTGRES_PASSWORD.
uv sync --locked --extra dev
docker compose up -d db
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

La API queda en `http://localhost:8000`; OpenAPI en `/docs`. Consulta
[Configuración](docs/setup.md), [API](docs/bdp-api.md) y
[arquitectura](docs/architecture.md).

## Servidor en lracloudops.com

Hay una configuración Docker para servir la API en `https://api.lracloudops.com`
con TLS automático de Caddy. Consulta [despliegue en este ordenador](docs/server.md)
para configurar DNS, el router y arrancar los servicios.

## Estado y alcance

La aplicación implementa pedidos, autenticación por claves, idempotencia y una
ruta de entrada para Retell. La integración con el sistema BDP externo todavía
no está implementada. Antes de producción hacen falta despliegue gestionado,
CI, gestión de secretos, observabilidad, política de privacidad y validar los
contratos reales de los proveedores. El plan priorizado está en
[docs/production-readiness.md](docs/production-readiness.md).

## Comprobaciones locales

```bash
uv run pytest
uv run ruff check app tests
```
