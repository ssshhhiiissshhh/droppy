#!/bin/sh
set -eu

APP_URL="${DROPPY_APP_URL:-https://186-246-28-195.nip.io}"
REPO_DIR="${DROPPY_REPO_DIR:-/opt/droppy}"
INFRA_DIR="$REPO_DIR/infra"

exec 9>/var/lock/droppy-deploy.lock
flock -w 900 9

cd "$REPO_DIR"

if [ "$(git branch --show-current)" != "main" ]; then
    echo "deploy_failed reason=repo_not_on_main" >&2
    exit 1
fi

git fetch origin main
git pull --ff-only origin main

cd "$INFRA_DIR"
docker compose up -d --build
docker compose exec -T caddy caddy reload --config /etc/caddy/Caddyfile

attempt=1
while [ "$attempt" -le 30 ]; do
    if DROPPY_APP_URL="$APP_URL" DROPPY_INFRA_DIR="$INFRA_DIR" "$INFRA_DIR/scripts/healthcheck.sh"; then
        echo "deploy_ok commit=$(git -C "$REPO_DIR" rev-parse --short HEAD)"
        exit 0
    fi

    echo "deploy_waiting attempt=$attempt"
    attempt=$((attempt + 1))
    sleep 5
done

docker compose ps
docker compose logs --tail=120 backend
docker compose logs --tail=120 worker
echo "deploy_failed reason=healthcheck_timeout" >&2
exit 1
