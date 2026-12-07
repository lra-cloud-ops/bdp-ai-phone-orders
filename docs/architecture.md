# Architecture

FastAPI exposes order, restaurant configuration, and operational routes.
SQLAlchemy 2 and Alembic use a shared PostgreSQL database. Orders have a
non-null restaurant foreign key and tenant-scoped idempotency key. Every order
read, update, and list query is filtered by the tenant resolved from the
presented API key; callers cannot select an order tenant in the request body.

Platform administration uses `ADMIN_API_KEY`, separate from tenant keys.
Restaurant credentials are generated with high entropy, stored as SHA-256
hashes, scoped to one restaurant, role-checked, revocable and rotatable. The
`restaurant_admin` role can read its own restaurant configuration; the
`restaurant_operator` role has order operations only. The optional legacy
`API_KEY` maps only to the seeded `default` restaurant and should be removed
after migration to per-restaurant credentials. There is no PostgreSQL row
level security, end-user identity provider, external secret vault, menu model,
or enforced usage metering yet. Restaurant credential issuance is a platform
admin operation; `/restaurants/me` never accepts a caller-selected tenant ID.
The bootstrap secret cannot administer restaurants directly; it only issues
operator credentials. Operator credentials are rotated/revoked separately.

The Retell endpoint checks the documented raw body signature and timestamp,
then stops with HTTP 501 because durable event persistence, agent-to-tenant
routing, and order extraction are not implemented. BDP remains a protocol
interface without a verified vendor contract or live client.

Request logs use structured JSON with a validated correlation ID, route
template, method, status, and elapsed time. They exclude bodies and customer
data. `/metrics` exposes process-local HTTP counters and duration sums; counters
reset on restart and do not include call or order business metrics. `/health`
is liveness; `/ready` requires the bootstrap key and checks PostgreSQL
connectivity and exact migration revision `0004_runtime_security`. Fixed-window
IP and tenant counters are stored in PostgreSQL so all API workers share limits.
Request bodies are capped at 1 MiB by default.
