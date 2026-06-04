#!/usr/bin/env bash
set -eu

APP_URL="${DROPPY_APP_URL:-https://186-246-28-195.nip.io}"
INFRA_DIR="${DROPPY_INFRA_DIR:-/opt/droppy/infra}"

cd "$INFRA_DIR"

curl -fsS "$APP_URL/health" >/dev/null
curl -fsS -o /dev/null "$APP_URL/"

for service in postgres backend worker miniapp caddy; do
  docker compose ps --services --filter status=running | grep -qx "$service"
done
docker compose exec -T postgres pg_isready -U droppy >/dev/null

echo "health_ok url=$APP_URL"
