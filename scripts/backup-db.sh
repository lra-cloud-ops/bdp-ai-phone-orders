#!/usr/bin/env bash
set -Eeuo pipefail

backup_dir="${1:-${BACKUP_LOCAL_DIR:-/var/backups/bdp-ai-phone-orders}}"
backup_remote="${BACKUP_REMOTE:-}"
retention_days="${BACKUP_RETENTION_DAYS:-30}"
alert_url="${BACKUP_ALERT_WEBHOOK:-}"
umask 077

notify_failure() {
    local rc=$?
    trap - ERR
    if [[ -n "$alert_url" ]] && command -v curl >/dev/null 2>&1; then
        curl --fail --silent --show-error --max-time 10 \
            -H 'Content-Type: application/json' \
            --data '{"text":"BDP database backup failed; inspect the protected backup log."}' \
            "$alert_url" >/dev/null 2>&1 || true
    fi
    printf '%s backup=failed exit=%s\n' "$(date -u +%FT%TZ)" "$rc" >&2
    exit "$rc"
}
trap notify_failure ERR

[[ -n "${BACKUP_AGE_RECIPIENT:-}" ]] || {
    echo "Set BACKUP_AGE_RECIPIENT outside the repository." >&2
    exit 2
}
[[ -n "$backup_remote" ]] || {
    echo "Set BACKUP_REMOTE to a dedicated rclone offsite prefix." >&2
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

mkdir -p "$backup_dir"
chmod 0700 "$backup_dir"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$backup_dir/bdp-orders-$timestamp.dump.age"
checksum_file="$backup_file.sha256"

docker compose exec -T db pg_dump -U bdp_app -d bdp_orders -Fc \
    | age -r "$BACKUP_AGE_RECIPIENT" -o "$backup_file"
chmod 0600 "$backup_file"
sha256sum "$backup_file" > "$checksum_file"
chmod 0600 "$checksum_file"

remote_dir="${backup_remote%/}"
rclone copyto "$backup_file" "$remote_dir/$(basename "$backup_file")" --immutable
rclone copyto "$checksum_file" "$remote_dir/$(basename "$checksum_file")" --immutable
remote_sum="$(rclone cat "$remote_dir/$(basename "$backup_file")" | sha256sum | awk '{print $1}')"
local_sum="$(sha256sum "$backup_file" | awk '{print $1}')"
[[ "$remote_sum" == "$local_sum" ]]

# Retention is constrained to this explicitly configured dedicated directory.
rclone delete "$remote_dir" --min-age "${retention_days}d" \
    --include 'bdp-orders-*.dump.age' --include 'bdp-orders-*.dump.age.sha256'
printf '%s backup=success file=%s remote=%s sha256=%s\n' \
    "$(date -u +%FT%TZ)" "$(basename "$backup_file")" "$remote_dir" "$local_sum"
