# Informe de rama: `main`

**Fecha de revisión:** 2026-12-07  
**HEAD:** `b539193` — merge de `feat/bdp-production-readiness` (PR #1)  
**Referencia remota:** `origin/main` apunta al mismo commit.  
**Estado inicial del árbol de trabajo:** limpio.  
**Método:** inspección estática de archivos y commits; no se ejecutaron pruebas.

## Resumen

`main` contiene una API FastAPI para recibir, consultar y actualizar pedidos, con persistencia mediante SQLAlchemy y PostgreSQL. Incluye una ruta de integración para Retell, autenticación mediante claves, idempotencia para la creación de pedidos y una migración inicial de Alembic.

Esta rama es anterior a `feat/bdp-complete-production`, revisada en esta conversación. En `main` no hay `Dockerfile` ni workflows de GitHub Actions; el `docker-compose.yml` solo levanta PostgreSQL. Por tanto, el fallo de Trivy observado en la otra rama no corresponde a los archivos de esta revisión de `main`.

## Aplicación

- **Tecnología:** Python 3.12 o posterior, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, psycopg y Alembic.
- **Versión declarada:** `0.1.0` en `pyproject.toml` y `app/main.py`.
- **Configuración:** `DATABASE_URL`, `API_KEY` y `RETELL_API_KEY` se leen del entorno o de `.env`.
- **Persistencia:** PostgreSQL; modelo `orders` con identificador UUID, cliente, modalidad, dirección opcional, artículos JSON, estado, fecha UTC, clave de idempotencia única y hash de la solicitud.
- **Migraciones:** una revisión inicial, `0001_initial_orders`, que crea la tabla o adapta una tabla heredada.

### Rutas HTTP

- `GET /`: estado básico de la aplicación.
- `GET /health`: health check.
- `/orders`: crear, listar, obtener por ID y actualizar el estado de pedidos. El router exige `X-API-Key`; crear pedido requiere además `Idempotency-Key`.
- `POST /integrations/retell/orders`: recepción de pedidos desde Retell. Exige `X-Retell-Token` e `Idempotency-Key`.

Los estados permitidos son `received`, `confirmed`, `preparing`, `completed` y `cancelled`, con transiciones controladas por la API. Reutilizar una clave de idempotencia con un contenido distinto produce un conflicto HTTP 409.

## Estructura principal

- `app/api/`: endpoints de pedidos y Retell.
- `app/core/security.py`: autenticación de la API con comparación segura de claves.
- `app/db/` y `app/models/`: conexión, base ORM y modelo de pedidos.
- `app/schemas/`: validación de pedidos y estados con Pydantic.
- `app/services/orders.py`: creación transaccional e idempotencia.
- `migrations/`: configuración Alembic y migración inicial.
- `tests/`: pruebas de endpoints, autenticación, idempotencia, persistencia y transiciones de estado.
- `start.sh`: sincroniza dependencias, valida configuración, levanta PostgreSQL e inicia Uvicorn local.
- `check.sh`: comprobaciones de herramientas, base de datos, API, pruebas y Ruff.
- `docker-compose.yml`: servicio PostgreSQL 17 con volumen persistente y health check; no define un servicio para la API.

Los archivos de integración `app/integrations/bdp.py`, `mock_bdp.py` y `retell.py` están vacíos. La ruta de Retell implementada está en `app/api/retell.py`; no hay integración BDP implementada en esos módulos.

## Dependencias y pruebas declaradas

Las dependencias principales están declaradas en `pyproject.toml` y fijadas en `uv.lock`. Hay dos archivos de pruebas, `tests/test_orders.py` y `tests/test_order_stability.py`, con 25 funciones de prueba detectadas estáticamente. No se ejecutaron durante esta revisión.

## Observaciones de alcance

- `README.md`, `docs/architecture.md`, `docs/bdp-api.md` y `docs/setup.md` están vacíos.
- `.env.example` no incluye `RETELL_API_KEY`, aunque `start.sh` la exige.
- PostgreSQL se publica en `192.168.1.45:5432`; el acceso depende de la configuración de red de esa máquina.
- No se encontró configuración de CI, construcción de imagen ni escaneo de contenedor en esta rama.
- El informe describe lo que contiene el checkout local de `main` en el commit indicado; no confirma cambios remotos posteriores.
