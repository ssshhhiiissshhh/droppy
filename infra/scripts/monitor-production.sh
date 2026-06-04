#!/bin/sh
set -eu

APP_URL="${DROPPY_APP_URL:-https://186-246-28-195.nip.io}"
BACKUP_DIR="${DROPPY_BACKUP_DIR:-/backups/droppy}"
BACKUP_MAX_AGE_HOURS="${DROPPY_BACKUP_MAX_AGE_HOURS:-36}"
DISK_USAGE_MAX_PERCENT="${DROPPY_DISK_USAGE_MAX_PERCENT:-85}"
INFRA_DIR="${DROPPY_INFRA_DIR:-/opt/droppy/infra}"

fail() {
  echo "monitor_failed check=$1 detail=$2" >&2
  exit 1
}

cd "$INFRA_DIR"

curl -fsS "$APP_URL/health" >/dev/null || fail "http_health" "$APP_URL/health"
curl -fsS -o /dev/null "$APP_URL/" || fail "http_root" "$APP_URL/"

for service in postgres backend worker miniapp caddy; do
  docker compose ps --services --filter status=running | grep -qx "$service" \
    || fail "compose_service" "$service"
done

docker compose exec -T postgres pg_isready -U droppy >/dev/null \
  || fail "postgres" "pg_isready"

if [ -d "$BACKUP_DIR" ]; then
  latest="$(find "$BACKUP_DIR" -name 'droppy-*.sql.gz' -type f -printf '%T@ %p\n' \
    | sort -nr \
    | head -n 1 \
    | cut -d' ' -f2-)"
  if [ -n "$latest" ]; then
    now="$(date +%s)"
    modified="$(stat -c %Y "$latest")"
    age_hours="$(((now - modified) / 3600))"
    if [ "$age_hours" -gt "$BACKUP_MAX_AGE_HOURS" ]; then
      fail "backup_age" "backup=$latest age_hours=$age_hours"
    fi
  else
    fail "backup_presence" "$BACKUP_DIR"
  fi
fi

disk_usage="$(df -P "$INFRA_DIR" | awk 'NR==2 {gsub("%", "", $5); print $5}')"
if [ "$disk_usage" -gt "$DISK_USAGE_MAX_PERCENT" ]; then
  fail "disk_usage" "usage_percent=$disk_usage"
fi

echo "monitor_ok url=$APP_URL disk_usage_percent=$disk_usage"
