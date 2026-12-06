# API

Tenant routes require `X-API-Key`, resolved to a restaurant and role. Platform
routes require an operator credential; the bootstrap `ADMIN_API_KEY` can only
issue operator credentials. `/ready` requires the bootstrap key and `/metrics`
requires an operator credential. `/health` is public liveness.

- `POST /orders` — create an order; requires `Idempotency-Key` (1–128 chars).
- `GET /orders?limit=20&offset=0` — tenant-scoped listing, max page size 100.
- `GET /orders/{order_id}` — tenant-scoped fetch; foreign tenant IDs return 404.
- `PATCH /orders/{order_id}/status` — conditional status transition.
- `GET /restaurants/me` — current restaurant configuration; admin role only.
- `POST /admin/operators` — bootstrap-key endpoint to create an attributable
  platform operator; returns a new secret once.
- `POST /admin/restaurants` — operator-only restaurant provisioning.
- `GET /admin/restaurants` — operator-only paginated restaurant listing.
- `POST /admin/restaurants/{restaurant_id}/credentials` — issue tenant key.
- `POST /admin/credentials/{credential_id}/rotate` and `DELETE ...` — rotate
  or revoke a tenant credential.
- `POST /admin/operators/{operator_id}/rotate` and `DELETE ...` — rotate or
  revoke an operator credential; the last active operator cannot be revoked.
- `GET /health` — public process liveness.
- `GET /ready` — PostgreSQL and exact schema readiness; bootstrap key required.
- `GET /metrics` — process-local Prometheus metrics; platform operator required.
- `GET /version` — app version and required Alembic revision.
- `POST /integrations/retell/webhook` — signature validation only; returns 501
  after validation because durable processing is not enabled.

The API limits request bodies (default 1 MiB), order item lists (50), requests
per IP (120/min) and per tenant (300/min). Limits are configurable and stored
in PostgreSQL for worker-shared counters. The IP limit uses the TCP peer unless
Uvicorn accepts forwarded headers from a configured trusted proxy. Configure
`FORWARDED_ALLOW_IPS` to exact proxy addresses; never trust arbitrary client
forwarding headers. A 429 includes `Retry-After`.

Use TLS at the reverse proxy. OpenAPI is available at `/docs` for local use;
disable or restrict it at the production edge if the API contract should not be
public.
