#!/usr/bin/env bash
# Nightly: BACKUP_DATABASE_URL is Neon's DIRECT (non-pooled) connection string.
set -euo pipefail
out="${BACKUP_DIR:-/var/backups/crm}/crm-$(date +%F).dump"
mkdir -p "$(dirname "$out")"
pg_dump --format=custom --no-owner "$BACKUP_DATABASE_URL" > "$out"
find "$(dirname "$out")" -name 'crm-*.dump' -mtime +14 -delete
# Then copy "$out" to storage OUTSIDE your host, for example: rclone copy "$out" remote:crm-backups
