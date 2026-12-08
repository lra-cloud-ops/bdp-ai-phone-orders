# Configuración local

## Requisitos

- Python 3.12 o posterior.
- `uv` para instalar y ejecutar dependencias bloqueadas en `uv.lock`.
- Docker y Docker Compose para PostgreSQL 17.

## Variables de entorno

Copia `.env.example` a `.env` y sustituye los valores de ejemplo por secretos
únicos:

| Variable | Uso |
| --- | --- |
| `DATABASE_URL` | URL SQLAlchemy de PostgreSQL |
| `POSTGRES_PASSWORD` | Contraseña inicial del usuario `bdp_app` del contenedor |
| `API_KEY` | Credencial para `/orders` |
| `RETELL_API_KEY` | Credencial para la ruta de entrada de Retell; opcional para arrancar la API |

La contraseña dentro de `DATABASE_URL` debe coincidir con
`POSTGRES_PASSWORD`. Si contiene caracteres reservados de URL, codifícalos como
URL. El puerto PostgreSQL de Compose solo se publica en `127.0.0.1`.

`DATABASE_URL` y `API_KEY` son necesarias para iniciar. Si falta
`RETELL_API_KEY`, la API principal sigue disponible, pero la ruta de Retell
responde `503` hasta que configures su credencial.

No subas `.env` al control de versiones ni reutilices credenciales entre
entornos. Si cambias la contraseña después de crear el volumen de PostgreSQL,
actualiza también el usuario dentro de la base; cambiar solo `.env` no cambia
la contraseña ya almacenada por PostgreSQL.

## Ejecutar

```bash
uv sync --locked --extra dev
docker compose up -d db
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Para el piloto local, `./start.sh` valida las variables, sincroniza dependencias,
inicia PostgreSQL, aplica las migraciones y arranca Uvicorn escuchando solo en
`127.0.0.1`. Deja la terminal abierta mientras uses la API. Para cambiar el
host de escucha, establece `APP_HOST` explícitamente.

## Comprobar y detener

```bash
uv run pytest
uv run ruff check app tests
curl http://localhost:8000/health
docker compose down
```

`docker compose down` conserva el volumen de datos. Para eliminarlo
deliberadamente, usa `docker compose down -v`; esto borra los datos locales.
