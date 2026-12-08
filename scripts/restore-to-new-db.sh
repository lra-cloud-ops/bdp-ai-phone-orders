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
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ -r "$backup_file" ]] || { echo "Backup file is not readable." >&2; exit 2; }
[[ -r "$BACKUP_AGE_IDENTITY" ]] || {
    echo "Backup identity is not readable." >&2
    exit 2
}
command -v age >/dev/null
command -v pg_restore >/dev/null
command -v psql >/dev/null
command -v python3 >/dev/null

service_dir="$(mktemp -d)"
chmod 0700 "$service_dir"
service_file="$service_dir/pg_service.conf"
cleanup_service() {
    rm -rf -- "$service_dir"
}
trap cleanup_service EXIT

recovery_database="$(PG_SERVICE_URL="$RECOVERY_DATABASE_URL" \
    python3 "$script_dir/write-pg-service.py" "$service_file" recovery)"
export PGSERVICEFILE="$service_file"
export PGSERVICE=recovery

recovery_database="$(psql -d "$recovery_database" -X -w -Atqc 'SELECT current_database()')"
[[ "$recovery_database" == *_recovery ]] || {
    echo "Recovery database name must end in _recovery." >&2
    exit 2
}

existing_objects="$(psql -X -w -Atqc "
    SELECT
        (SELECT count(*) FROM pg_class WHERE relnamespace = 'public'::regnamespace)
        + (SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace)
        + (SELECT count(*) FROM pg_type WHERE typnamespace = 'public'::regnamespace)
        + (SELECT count(*) FROM pg_namespace
           WHERE nspname NOT IN ('pg_catalog', 'information_schema', 'public')
             AND nspname NOT LIKE 'pg_toast%')
")"
[[ "$existing_objects" == "0" ]] || {
    echo "Recovery database is not empty; refusing to restore over existing objects." >&2
    exit 2
}

checksum_file="$backup_file.sha256"
[[ -r "$checksum_file" ]] || {
    echo "Backup checksum file is missing." >&2
    exit 2
}
(cd "$(dirname "$backup_file")" && sha256sum --check "$(basename "$checksum_file")")

age -d -i "$BACKUP_AGE_IDENTITY" "$backup_file" | pg_restore --list >/dev/null
age -d -i "$BACKUP_AGE_IDENTITY" "$backup_file" \
    | pg_restore --dbname "$recovery_database" \
        --single-transaction --exit-on-error --no-owner --no-acl

printf '%s restore=success target=%s backup=%s\n' \
    "$(date -u +%FT%TZ)" "$recovery_database" "$(basename "$backup_file")"
