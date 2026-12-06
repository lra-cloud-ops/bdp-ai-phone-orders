# Backup and restore

The repository contains a daily cron entry (`deploy/bdp-backup.cron`) and
operator wrapper. Installation is an explicit host operation; no schedule,
remote storage, credentials, or alert destination is provisioned by CI. Until
an operator installs and tests these components, automated backups are not
active and the service is not production-ready.

Configure a dedicated offsite `rclone` destination and a protected
`/etc/bdp-ai-phone-orders/backup.env` (mode `0600`) with:

```sh
BACKUP_AGE_RECIPIENT=age1...
BACKUP_REMOTE=remote:bdp-ai-phone-orders/database
BACKUP_RETENTION_DAYS=30
BACKUP_LOCAL_DIR=/var/backups/bdp-ai-phone-orders
BACKUP_ALERT_WEBHOOK=https://your-approved-alert-ingress/
BDP_PROJECT_DIR=/opt/bdp-ai-phone-orders
```

Keep the age private identity and rclone credentials off the application host
where practical; never put them in the repository. Provision `age`, `rclone`,
`curl`, PostgreSQL client tools, and Docker Compose on the backup host. Install
the cron entry as `/etc/cron.d/bdp-ai-phone-orders-backup` after reviewing its
project path. Each run creates a custom-format dump, encrypts it with age,
uploads it to the dedicated remote prefix, verifies its SHA-256 sidecar against
the remote object, applies configured retention, and records a result. Failure
alerts are best-effort; monitoring must alert on absence of a daily success log
as well. The webhook URL is a secret.

Manual backup (requires `age`, `rclone`, Docker Compose and the variables
above):

```sh
scripts/backup-db.sh
```

Restore only into a new, isolated recovery database after decrypting with the
separate age identity:

```sh
BACKUP_AGE_IDENTITY=/secure/path/backup-identity.txt \
RECOVERY_DATABASE_URL='postgresql://recovery-host/new_recovery_db_recovery' \
CONFIRM_NEW_RECOVERY_DATABASE=YES \
  scripts/restore-to-new-db.sh backup.dump.age
```

Restore requires a target database whose name ends `_recovery`, an explicit
confirmation variable, and never uses `--clean`; it validates the archive and
restores in a single transaction. Use a newly created isolated PostgreSQL
database with restricted network access, then verify Alembic revision, row
counts, constraints, application readiness, and representative tenant-scoped
reads. Do not reuse a target containing data.

**Recovery objectives (provisional):** daily backups imply an RPO target of at
most 24 hours. Set an RTO target of 4 hours for the three-pilot service. Neither
objective is demonstrated until a timed restore drill succeeds; record actual
completion time and data-loss window in the operations log. Backup and restore
scripts have not been executed in this environment because Docker/PostgreSQL
recovery infrastructure and offsite credentials are unavailable. Never run a
restore drill against production.
