#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "$#" -ne 1 || -z "${RECOVERY_DATABASE_URL:-}" \
    || -z "${BACKUP_AGE_IDENTITY:-}" \
    || "${CONFIRM_NEW_RECOVERY_DATABASE:-}" != "YES" ]]; then
    cat >&2 <<'USAGE'
Usage: set RECOVERY_DATABASE_URL to a NEW, isolated recovery database,
BACKUP_AGE_IDENTITY to the protected age identity path, and
CONFIRM_NEW_RECOVERY_DATABASE=YES; then pass one .dump.age file.
This command never targets a configured application database automatically.
USAGE
    exit 2
fi

backup_file="$1"
[[ -r "$backup_file" ]] || { echo "Backup file is not readable." >&2; exit 2; }
command -v age >/dev/null
command -v pg_restore >/dev/null
command -v psql >/dev/null
recovery_database="$(psql "$RECOVERY_DATABASE_URL" -XAtqc 'SELECT current_database()')"
[[ "$recovery_database" == *_recovery ]] || {
    echo "Recovery database name must end in _recovery." >&2
    exit 2
}
existing_tables="$(psql "$RECOVERY_DATABASE_URL" -XAtqc \
    "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')")"
[[ "$existing_tables" == "0" ]] || {
    echo "Recovery database is not empty; refusing to restore over existing objects." >&2
    exit 2
}
if [[ -r "$backup_file.sha256" ]]; then
    (cd "$(dirname "$backup_file")" && sha256sum --check "$(basename "$backup_file").sha256")
fi
age -d -i "$BACKUP_AGE_IDENTITY" "$backup_file" | pg_restore --list >/dev/null
age -d -i "$BACKUP_AGE_IDENTITY" "$backup_file" \
    | pg_restore --single-transaction --exit-on-error --no-owner \
        --dbname "$RECOVERY_DATABASE_URL"
printf '%s restore=success target_suffix=_recovery backup=%s\n' \
    "$(date -u +%FT%TZ)" "$(basename "$backup_file")"
