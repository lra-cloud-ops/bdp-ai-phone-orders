# Operations

Use `/health` for public process liveness. `/ready` requires the bootstrap key
and verifies PostgreSQL plus the exact schema revision. `/metrics` requires a
platform operator credential and contains process-local HTTP counters by
route/status and duration sums. Request rate-limit counters are PostgreSQL
backed and shared by workers. Logs are structured JSON with correlation IDs,
route templates and elapsed time; they exclude request bodies and customer
data.

No business metrics for calls, created orders, integration failures, or tenant
consumption exist yet. Set alerts for container health, disk usage, database
availability, backup age, and repeated HTTP 5xx at the host/proxy. Restart
policy is `unless-stopped`. Review logs without copying personal data into
tickets. Run backup restore drills and database migration checks before each
release. Application rollback is allowed only to a release >=0.3.0 that
understands schema revision `0004_runtime_security`; versions before 0.3.0 are
rejected by release and deploy workflows. Keep the database schema forward and
never run `alembic downgrade` as rollback. Direct
host-level Compose access can bypass GitHub workflow policy and must be
restricted to release operators. See the backup restore drill procedure before
any recovery operation.
