# BDP AI Phone Orders

API FastAPI para gestionar pedidos telefónicos con aislamiento por restaurante.
El backend usa SQLAlchemy 2, PostgreSQL y Alembic. Las claves de restaurante
son independientes y se guardan como hashes; la administración usa operadores
identificables y eventos de auditoría.

## Desarrollo local

Requiere Python 3.12 y `uv`. Copia `.env.example` a `.env` y configura un
`DATABASE_URL` de desarrollo. No uses credenciales reales en pruebas.

```sh
uv sync --locked --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

En Compose, aplica el esquema como paso explícito antes de iniciar la API:

```sh
docker compose run --rm --no-deps api alembic upgrade head
docker compose up -d api
```

La aplicación nunca migra el esquema al arrancar. En producción, `APP_ENV`
requiere una URL PostgreSQL explícita y una clave `ADMIN_API_KEY` robusta.
Usa esa clave maestra solo para emitir operadores; guarda las claves nuevas
fuera del repositorio. Revisa [setup](docs/setup.md) y [deployment](docs/deployment.md).

## Integraciones

Retell tiene verificación de firma, pero el endpoint permanece desactivado
funcionalmente y responde `501` después de validar la firma: no persiste eventos
ni crea pedidos. BDP tiene solo una interfaz desacoplada; no existe un contrato
BDP verificado en este repositorio. Consulta [Retell](docs/retell-integration.md)
y [BDP](docs/bdp-integration.md).

## Validación

```sh
uv run ruff check app tests migrations
uv run pytest -q
```

CI ejecuta PostgreSQL efímero y pruebas de migración/integración. Las pruebas
PostgreSQL locales se omiten si no configuras explícitamente una base de pruebas
aislada. Backups cifrados requieren configurar almacenamiento externo y probar
una restauración antes del piloto.

Este repositorio aún requiere validación externa de PostgreSQL, Docker, backups,
Retell y BDP antes de aceptar pedidos comerciales.
