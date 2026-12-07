# Deployment

Compose runs the API and PostgreSQL on a private bridge. PostgreSQL has a
persistent volume and no host port; the API binds to loopback for a host
reverse proxy or Cloudflare Tunnel. The runtime is non-root and no longer runs
migrations during application startup. Apply migrations explicitly from the
release image, only after a verified backup:

```sh
docker compose pull api
./scripts/run-scheduled-backup.sh
docker compose run --rm --no-deps api alembic upgrade head
docker compose up -d --no-build --wait api
```

`/ready` verifies the database and exact current Alembic revision. It requires
the bootstrap key, which Compose's local healthcheck reads from the container
environment without printing it. `/metrics` requires an operator key.

CI runs Ruff, pytest and an ephemeral PostgreSQL 17 migration/integration job.
Separate workflows run CodeQL, Gitleaks, pip-audit and Trivy, build the image,
and publish a release image. Release/deploy workflows reject versions below
0.3.0. Deployment pins the resolved GHCR image by digest for its migration and
API steps, makes an encrypted backup first, waits for Compose health, and checks
the reported version. GitHub's `production` environment must be configured with
required reviewers outside the repository. No production deployment has run.

Host access can bypass workflow controls; restrict Docker/SSH to release
operators. Store the platform bootstrap secret, tenant credentials, database
password, age identity, rclone config and alert URL in protected secret stores.
Uvicorn accepts forwarded client IPs only from `FORWARDED_ALLOW_IPS`; set this
to exact reverse-proxy addresses and make that proxy overwrite `X-Forwarded-For`.
Do not use `*` or trust caller-provided forwarding headers.

The `lracloudops` repository should consume the versioned GHCR image and manage
its own DNS/tunnel and infrastructure. Do not copy application code into that
repository. The €8–14 monthly target still needs actual provider quotes,
including VAT, IPv4, storage, external backup and monitoring costs.
