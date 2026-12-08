#!/usr/bin/env bash
set -Eeuo pipefail

backup_dir="${1:-${BACKUP_LOCAL_DIR:-/var/backups/bdp-ai-phone-orders}}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
backup_remote="${BACKUP_REMOTE:-}"
retention_days="${BACKUP_RETENTION_DAYS:-30}"
alert_url="${BACKUP_ALERT_WEBHOOK:-}"
unset BACKUP_ALERT_WEBHOOK
temp_file=""
checksum_tmp=""
service_dir=""
alert_config_tmp=""
umask 077

cleanup() {
    [[ -z "$temp_file" ]] || rm -f -- "$temp_file"
    [[ -z "$checksum_tmp" ]] || rm -f -- "$checksum_tmp"
    [[ -z "$service_dir" ]] || rm -rf -- "$service_dir"
    [[ -z "$alert_config_tmp" ]] || rm -f -- "$alert_config_tmp"
}

notify_failure() {
    local rc=$?
    trap - ERR
    if [[ -n "$alert_url" ]] && command -v curl >/dev/null 2>&1; then
        if alert_config_tmp="$(mktemp)"; then
            if printf '%s' "$alert_url" \
                | python3 "$script_dir/write-curl-config.py" "$alert_config_tmp"; then
                curl -q --config "$alert_config_tmp" >/dev/null 2>&1 || true
            fi
        fi
    fi
    alert_url=""
    printf '%s backup=failed exit=%s\n' "$(date -u +%FT%TZ)" "$rc" >&2
    exit "$rc"
}
trap cleanup EXIT
trap notify_failure ERR

[[ -n "${BACKUP_AGE_RECIPIENT:-}" ]] || {
    echo "Set BACKUP_AGE_RECIPIENT outside the repository." >&2
    exit 2
}
[[ -n "$backup_remote" ]] || {
    echo "Set BACKUP_REMOTE to a dedicated offsite prefix." >&2
    exit 2
}
[[ "${backup_remote%/}" == *bdp-ai-phone-orders/database ]] || {
    echo "BACKUP_REMOTE must end in the dedicated bdp-ai-phone-orders/database prefix." >&2
    exit 2
}
[[ "$retention_days" =~ ^[1-9][0-9]*$ ]] || {
    echo "BACKUP_RETENTION_DAYS must be a positive integer." >&2
    exit 2
}
command -v age >/dev/null
command -v rclone >/dev/null

if [[ -n "${BACKUP_DATABASE_URL:-}" ]]; then
    command -v pg_dump >/dev/null
    command -v python3 >/dev/null
fi

mkdir -p "$backup_dir"
chmod 0700 "$backup_dir"
timestamp="$(date -u +%Y%m%dT%H%M%S%NZ)"
backup_name="bdp-orders-$timestamp.dump.age"
backup_file="$backup_dir/$backup_name"
temp_file="$backup_file.tmp"
checksum_file="$backup_file.sha256"
checksum_tmp="$checksum_file.tmp"

if [[ -n "${BACKUP_DATABASE_URL:-}" ]]; then
    service_dir="$(mktemp -d)"
    chmod 0700 "$service_dir"
    service_file="$service_dir/pg_service.conf"
    PG_SERVICE_URL="$BACKUP_DATABASE_URL" \
        python3 "$script_dir/write-pg-service.py" "$service_file" backup >/dev/null
    PGSERVICEFILE="$service_file" PGSERVICE=backup pg_dump -Fc \
        | age -r "$BACKUP_AGE_RECIPIENT" -o "$temp_file"
else
    docker compose exec -T db pg_dump -U bdp_app -d bdp_orders -Fc \
        | age -r "$BACKUP_AGE_RECIPIENT" -o "$temp_file"
fi

chmod 0600 "$temp_file"
mv -- "$temp_file" "$backup_file"
temp_file=""
(cd "$backup_dir" && sha256sum "$backup_name" >"$checksum_tmp")
chmod 0600 "$checksum_tmp"
mv -- "$checksum_tmp" "$checksum_file"
checksum_tmp=""

remote_dir="${backup_remote%/}"
rclone copyto "$backup_file" "$remote_dir/$backup_name" --immutable
rclone copyto "$checksum_file" "$remote_dir/$backup_name.sha256" --immutable
remote_sum="$(rclone cat "$remote_dir/$backup_name" | sha256sum | awk '{print $1}')"
remote_checksum="$(rclone cat "$remote_dir/$backup_name.sha256" | awk 'NR == 1 {print $1}')"
local_sum="$(sha256sum "$backup_file" | awk '{print $1}')"
[[ "$remote_sum" == "$local_sum" ]]
[[ "$remote_checksum" == "$local_sum" ]]

# Retention is limited to this dedicated backup prefix.
rclone delete "$remote_dir" --min-age "${retention_days}d" \
    --include 'bdp-orders-*.dump.age' \
    --include 'bdp-orders-*.dump.age.sha256'
find "$backup_dir" -type f \
    \( -name 'bdp-orders-*.dump.age' -o -name 'bdp-orders-*.dump.age.sha256' \) \
    -mtime "+$retention_days" -delete

printf '%s backup=success file=%s sha256=%s\n' \
    "$(date -u +%FT%TZ)" "$backup_name" "$local_sum"
