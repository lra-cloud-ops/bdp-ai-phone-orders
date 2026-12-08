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
[[ -r "$BACKUP_AGE_IDENTITY" ]] || {
    echo "Backup identity is not readable." >&2
    exit 2
}
command -v age >/dev/null
command -v pg_restore >/dev/null
command -v psql >/dev/null

service_dir="$(mktemp -d)"
chmod 0700 "$service_dir"
service_file="$service_dir/pg_service.conf"
cleanup_service() {
    rm -rf -- "$service_dir"
}
trap cleanup_service EXIT

# Parse the secret URL from the environment into a protected libpq service file.
# This keeps the password out of psql/pg_restore process arguments.
recovery_database="$(python3 - "$service_file" <<'PY'
import os
import sys
from urllib.parse import parse_qsl, unquote, urlsplit

parsed = urlsplit(os.environ["RECOVERY_DATABASE_URL"])
if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
    raise SystemExit("RECOVERY_DATABASE_URL must use PostgreSQL")
if not parsed.hostname or not parsed.username or not parsed.path.strip("/"):
    raise SystemExit("RECOVERY_DATABASE_URL must specify host, user and database")
if parsed.fragment:
    raise SystemExit("RECOVERY_DATABASE_URL must not contain a fragment")

values = {
    "host": parsed.hostname,
    "port": str(parsed.port or 5432),
    "dbname": unquote(parsed.path.lstrip("/")),
    "user": unquote(parsed.username),
}
if parsed.password is not None:
    values["password"] = unquote(parsed.password)

allowed_query_keys = {
    "application_name",
    "channel_binding",
    "connect_timeout",
    "gssencmode",
    "keepalives",
    "keepalives_count",
    "keepalives_idle",
    "keepalives_interval",
    "options",
    "sslcert",
    "sslcrl",
    "sslcrldir",
    "sslkey",
    "sslmode",
    "sslpassword",
    "sslrootcert",
    "target_session_attrs",
    "tcp_user_timeout",
}
for key, value in parse_qsl(parsed.query, keep_blank_values=True):
    if key not in allowed_query_keys or key in values:
        raise SystemExit(f"Unsupported PostgreSQL URL parameter: {key}")
    values[key] = value

def quote_conninfo(value):
    if any(char in value for char in "\r\n\x00"):
        raise SystemExit("PostgreSQL connection values may not contain line breaks")
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"

with open(sys.argv[1], "w", encoding="utf-8") as service_file:
    service_file.write("[recovery]\n")
    for key, value in values.items():
        service_file.write(f"{key}={quote_conninfo(value)}\n")
os.chmod(sys.argv[1], 0o600)
print(values["dbname"])
PY
)"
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
")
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
        --single-transaction --exit-on-error --no-owner

printf '%s restore=success target=%s backup=%s\n' \
    "$(date -u +%FT%TZ)" "$recovery_database" "$(basename "$backup_file")"
