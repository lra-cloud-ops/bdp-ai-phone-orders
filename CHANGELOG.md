# Changelog

## 0.3.0 (unreleased)

- Added tenant-scoped restaurant credentials, operator roles, rotation and
  revocation, with separate bootstrap-only operator issuance.
- Added administrative audit rows, shared PostgreSQL request limits, body-size
  limits, order item-count validation and protected operational endpoints.
- Added Alembic revision `0004_runtime_security`, blocking destructive rollback,
  and separated one-off migrations from API startup.
- Added deterministic pagination ordering, unique restaurant phone/agent
  mapping indexes, and expanded PostgreSQL integration coverage.
- Pinned verified GitHub Actions revisions and updated release/deploy flow to
  back up, migrate forward, deploy an image digest and check reported version.
- Retell order processing remains unavailable; BDP remains an interface only.
