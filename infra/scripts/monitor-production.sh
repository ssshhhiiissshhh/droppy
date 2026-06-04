#!/usr/bin/env bash
set -eu

APP_URL="${DROPPY_APP_URL:-https://186-246-28-195.nip.io}"
BACKUP_DIR="${DROPPY_BACKUP_DIR:-/backups/droppy}"
BACKUP_MAX_AGE_HOURS="${DROPPY_BACKUP_MAX_AGE_HOURS:-36}"
DISK_USAGE_MAX_PERCENT="${DROPPY_DISK_USAGE_MAX_PERCENT:-85}"
INFRA_DIR="${DROPPY_INFRA_DIR:-/opt/droppy/infra}"
ALERT_BOT_TOKEN="${DROPPY_MONITOR_ALERT_BOT_TOKEN:-}"
ALERT_CHAT_ID="${DROPPY_MONITOR_ALERT_CHAT_ID:-}"
ALERT_STATE_FILE="${DROPPY_MONITOR_ALERT_STATE_FILE:-/var/lib/droppy-monitor/state}"

read_alert_state() {
  if [ -r "$ALERT_STATE_FILE" ]; then
    head -n 1 "$ALERT_STATE_FILE"
  fi
}

write_alert_state() {
  state="$1"
  dir="$(dirname "$ALERT_STATE_FILE")"
  tmp="$ALERT_STATE_FILE.tmp.$$"

  mkdir -p "$dir" 2>/dev/null || return 0
  printf '%s\n' "$state" >"$tmp" 2>/dev/null || return 0
  mv "$tmp" "$ALERT_STATE_FILE" 2>/dev/null || {
    rm -f "$tmp" 2>/dev/null || true
    return 0
  }
}

send_alert() {
  text="$1"

  if [ "${DROPPY_MONITOR_ALERT_DRY_RUN:-}" = "1" ]; then
    echo "monitor_alert_dry_run text=$text"
    return 0
  fi

  if [ -z "$ALERT_BOT_TOKEN" ] || [ -z "$ALERT_CHAT_ID" ]; then
    return 0
  fi

  if ! command -v python3 >/dev/null 2>&1; then
    echo "monitor_alert_failed reason=python3_missing" >&2
    return 0
  fi

  if ! DROPPY_MONITOR_ALERT_TEXT="$text" python3 - <<'PY'
import os
import sys
import urllib.parse
import urllib.request

token = os.environ["DROPPY_MONITOR_ALERT_BOT_TOKEN"]
chat_id = os.environ["DROPPY_MONITOR_ALERT_CHAT_ID"]
text = os.environ["DROPPY_MONITOR_ALERT_TEXT"]

url = f"https://api.telegram.org/bot{token}/sendMessage"
payload = urllib.parse.urlencode(
    {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": "true",
    }
).encode()
request = urllib.request.Request(url, data=payload, method="POST")
with urllib.request.urlopen(request, timeout=10) as response:
    if response.status >= 400:
        sys.exit(1)
PY
  then
    echo "monitor_alert_failed reason=telegram_send" >&2
  fi
}

fail() {
  check="$1"
  detail="$2"
  signature="fail check=$check detail=$detail"
  previous="$(read_alert_state || true)"

  echo "monitor_failed check=$1 detail=$2" >&2
  if [ "$previous" != "$signature" ]; then
    send_alert "Droppy monitor FAILED
check=$check
detail=$detail
url=$APP_URL
host=$(hostname)
time=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    write_alert_state "$signature"
  fi
  exit 1
}

cd "$INFRA_DIR" || fail "infra_dir" "$INFRA_DIR"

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

previous="$(read_alert_state || true)"
if [ "${previous#fail }" != "$previous" ]; then
  send_alert "Droppy monitor RECOVERED
url=$APP_URL
host=$(hostname)
time=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
fi
write_alert_state "ok"

echo "monitor_ok url=$APP_URL disk_usage_percent=$disk_usage"
