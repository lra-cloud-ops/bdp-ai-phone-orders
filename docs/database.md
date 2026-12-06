# Database

PostgreSQL is the production target. Revisions 0001–0003 create the initial
`orders` schema, assign legacy orders to the `default` restaurant, then create
restaurants and hashed credentials, remove the silent `restaurant_id` default,
and add the orders foreign key. Revision 0004 adds shared rate-limit buckets,
platform operator credentials and audit events, plus unique indexes for Retell
agent IDs and phone numbers. Migration 0001 backfills idempotency fields for
legacy rows. The migration test currently exercises a legacy SQLite database;
CI separately applies all migrations to ephemeral PostgreSQL and checks its
result. PostgreSQL integration checks also cover constraints, unique keys,
foreign keys, indexes, tenant scoping, UTC timestamps, and conditional writes.
Those checks have not run locally when no PostgreSQL test service is present.
`created_at` is timezone-aware UTC; SQLite drops timezone metadata, which the
SQLAlchemy type restores when reading SQLite rows.

Order writes commit in the service layer and roll back on database errors.
Idempotency hashes the tenant ID and caller key before storing it, while the
request body hash detects conflicting replays. Status changes use a conditional
UPDATE to detect concurrent transitions.

For schema changes, add a new Alembic revision and verify forward upgrade on a
disposable PostgreSQL database before release. Never use Alembic downgrade as
application rollback: revisions 0002 and 0003 explicitly refuse downgrade
because that would erase tenant ownership, credentials, rate counters or audit
history. Keep schema forward and roll back only to a compatible application
image (version >=0.3.0). No
real database was migrated during this work.
