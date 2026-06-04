#!/usr/bin/env bash
set -eu

BACKUP_DIR="${DROPPY_BACKUP_DIR:-/backups/droppy}"
POSTGRES_IMAGE="${DROPPY_RESTORE_DRILL_POSTGRES_IMAGE:-postgres:16-alpine}"

latest="$(find "$BACKUP_DIR" -name 'droppy-*.sql.gz' -type f -printf '%T@ %p\n' \
  | sort -nr \
  | head -n 1 \
  | cut -d' ' -f2-)"

if [ -z "$latest" ]; then
  echo "restore_drill_failed reason=no_backup backup_dir=$BACKUP_DIR" >&2
  exit 1
fi

container="droppy-restore-drill-$$"
cleanup() {
  docker rm -f "$container" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker run \
  -d \
  --name "$container" \
  -e POSTGRES_USER=droppy \
  -e POSTGRES_PASSWORD=droppy \
  -e POSTGRES_DB=droppy \
  "$POSTGRES_IMAGE" >/dev/null

attempt=1
while [ "$attempt" -le 30 ]; do
  if docker exec "$container" pg_isready -U droppy >/dev/null 2>&1; then
    break
  fi
  attempt=$((attempt + 1))
  sleep 1
done

docker exec "$container" pg_isready -U droppy >/dev/null
gunzip -c "$latest" | docker exec -i "$container" psql -v ON_ERROR_STOP=1 -U droppy droppy >/dev/null
docker exec "$container" psql -U droppy -d droppy -Atc "select count(*) from users;" >/dev/null

echo "restore_drill_ok backup=$latest"
