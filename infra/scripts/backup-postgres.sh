#!/usr/bin/env bash
set -eu

BACKUP_DIR="${DROPPY_BACKUP_DIR:-/backups/droppy}"
RETENTION_DAYS="${DROPPY_BACKUP_RETENTION_DAYS:-14}"
INFRA_DIR="${DROPPY_INFRA_DIR:-/opt/droppy/infra}"
RCLONE_DEST="${DROPPY_BACKUP_RCLONE_DEST:-}"

mkdir -p "$BACKUP_DIR"
cd "$INFRA_DIR"

stamp="$(date -u +%Y%m%d-%H%M%S)"
tmp="$BACKUP_DIR/.droppy-$stamp.sql.gz.tmp"
out="$BACKUP_DIR/droppy-$stamp.sql.gz"

docker exec droppy-postgres pg_dump -U droppy droppy | gzip -c > "$tmp"
gzip -t "$tmp"
mv "$tmp" "$out"
chmod 600 "$out"

find "$BACKUP_DIR" -name "droppy-*.sql.gz" -type f -mtime +"$RETENTION_DAYS" -delete

if [ -n "$RCLONE_DEST" ] && command -v rclone >/dev/null 2>&1; then
  rclone copy "$out" "$RCLONE_DEST"
fi

echo "backup_ok path=$out"
