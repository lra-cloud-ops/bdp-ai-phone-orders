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

La aplicación implementa pedidos, autenticación por claves e idempotencia. La
ruta de Retell valida la firma, pero aún no crea pedidos porque falta el mapeo
de eventos; la integración con BDP externo todavía no está implementada. Antes
de producción hacen falta contrato probado con BDP y Retell, despliegue y
recuperación operables, controles de acceso, observabilidad y política de
privacidad. El estado priorizado está en
[preparación para producción](docs/production-readiness.md) y el descubrimiento
BDP en [docs/bdp-integration-discovery.md](docs/bdp-integration-discovery.md).
Los procedimientos de recuperación están en
[docs/backup-and-restore.md](docs/backup-and-restore.md).

## Comprobaciones locales

```bash
uv run pytest
uv run ruff check app tests
```
