# Security controls and remaining gaps

Implemented controls:

- Tenant credentials are high-entropy values, persisted as SHA-256 hashes, and
  scoped to a restaurant. Tenant order queries use the authenticated principal.
- Separate platform operator credentials map to `actor_id`; the bootstrap
  `ADMIN_API_KEY` can issue operators but cannot use restaurant management APIs.
- Administrative requests create audit rows with actor, operation/template,
  resource identifier, UTC time and outcome. They do not include request bodies,
  customer data or credentials.
- Order writes require explicit tenant IDs, database foreign keys and unique
  tenant-scoped idempotency keys. Status transitions use conditional updates.
- PostgreSQL-backed fixed-window rate counters are shared across API workers;
  request bodies are capped and order input constrains item count and lengths.
- `/metrics` requires an operator, `/ready` requires the bootstrap key, and
  Compose binds the API only to loopback. PostgreSQL has no published port.
- Production configuration requires an explicit psycopg PostgreSQL URL and
  strong distinct platform and legacy keys. The container runs as non-root.
- Request logs omit bodies and use route templates. Retell signatures are
  checked against the original body and a timestamp window.

PostgreSQL RLS is **not enabled**. The current Compose database role owns the
application schema and migrations run under that same role. A policy attached
to tables owned by that role could be bypassed unless FORCE RLS and a separate
non-owner, non-BYPASSRLS application role were deployed and tested. Until an
operator/migration role split and real PostgreSQL policy tests exist, tenant
isolation relies on service-level scoping, FK/unique/check constraints and
negative tests. This remains a defense-in-depth gap.

Remaining controls before a pilot include a verified Retell processing contract,
tested encrypted remote backup/restore, data-retention and deletion policy,
public TLS/reverse-proxy validation, rate-limit tuning behind the actual proxy,
security scanner execution, and production environment reviewer configuration.
See [SECURITY.md](../SECURITY.md) for private vulnerability reporting.

The vulnerability triage policy, release criteria, exception process and the
current Debian Trixie HIGH findings are documented in
[Vulnerability management](vulnerability-management.md).
