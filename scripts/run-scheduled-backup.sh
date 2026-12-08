#!/usr/bin/env bash
set -Eeuo pipefail

config_file="${BACKUP_CONFIG_FILE:-/etc/bdp-ai-phone-orders/backup.env}"
umask 077
[[ -r "$config_file" ]] || {
    echo "Protected backup configuration is unreadable: $config_file" >&2
    exit 2
}
# Provision this file with mode 0600; it is never committed to the repository.
set -a
source "$config_file"
set +a

project_dir="${BDP_PROJECT_DIR:-/opt/bdp-ai-phone-orders}"
log_file="${BACKUP_LOG_FILE:-/var/log/bdp-ai-phone-orders-backup.log}"
cd "$project_dir"
exec >>"$log_file" 2>&1
chmod 0600 "$log_file"
exec ./scripts/backup-db.sh
