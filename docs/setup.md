# Local setup

Requirements: Python 3.12, `uv`, and PostgreSQL 15 or newer. For local
development, configure `DATABASE_URL` and `ADMIN_API_KEY` in your local
environment. `API_KEY` is a temporary compatibility key mapped only to the
seeded `default` restaurant. Do not configure a JSON tenant key map; issue
separate restaurant keys through the platform admin API after migration.
`ADMIN_API_KEY` is a bootstrap-only master key used to create attributable
platform operators; use a generated operator credential for routine admin work.
Keep `.env` out of source control and do not place real secrets in tickets.

```sh
uv sync --locked --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Run checks with `uv run pytest -q` and `uv run ruff check app tests migrations`.
PostgreSQL integration tests require the dedicated local `bdp_test` database
and explicit `ALLOW_POSTGRES_TESTS=1`; CI starts an ephemeral PostgreSQL
service, applies Alembic, then runs the integration suite. SQLite tests do not
validate PostgreSQL-specific behavior.

## Docker Compose

Set `POSTGRES_PASSWORD`, `ADMIN_API_KEY`, and optionally legacy `API_KEY` in
the untracked `.env`, then run `docker compose up --build -d`. `APP_ENV` is
fixed to production in Compose, so the application requires an explicit
PostgreSQL `DATABASE_URL` and a strong admin key. The API listens on
127.0.0.1:8000 for a local reverse proxy; PostgreSQL has no published host
port. The API container does not migrate at startup. Run the migration command
in [deployment](deployment.md) explicitly before starting a new release.

Generate `POSTGRES_PASSWORD` with a URL-safe high-entropy value because Compose
also places it in the SQLAlchemy URL. Protect the `.env` file with mode 0600.
Set `FORWARDED_ALLOW_IPS` to the exact trusted reverse proxy peer addresses.
The default trusts only loopback. `RATE_LIMIT_IP_PER_MINUTE`,
`RATE_LIMIT_TENANT_PER_MINUTE`, and `MAX_REQUEST_BODY_BYTES` have conservative
defaults suitable for initial traffic and should be load-tested.
