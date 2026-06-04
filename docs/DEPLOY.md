# Деплой Droppy на VPS — шпаргалка

Что получается на выходе: бэкенд (бот + API + воркер) + Postgres + Mini App + Caddy (HTTPS) на одном VPS; landing — на Vercel.

## 0. Подготовка

- VPS: 1 vCPU / 2 GB RAM / 30 GB SSD, Ubuntu 24.04, **не-РФ IP** (либо РФ + рабочий `BOT_PROXY`).
- Домен: например `app.droppy.ru`. Прописать A-record на IP VPS.
- На Vercel должен быть задеплоен только `apps/landing`.

## 1. На VPS — окружение

```bash
# Свежий Ubuntu
sudo apt update && sudo apt install -y docker.io docker-compose-plugin git curl

# Swap 1 GB (если RAM 1 GB)
sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Firewall
sudo ufw allow 22/tcp && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp
sudo ufw --force enable
```

## 2. Код и секреты

```bash
sudo mkdir -p /opt/droppy && sudo chown $USER /opt/droppy
git clone <ваш-git-url> /opt/droppy
cd /opt/droppy/infra
cp .env.example .env
# Заполнить:
#   BOT_TOKEN, POSTGRES_PASSWORD, API_DOMAIN, CORS_ORIGINS, MINIAPP_URL
# Опционально: BOT_PROXY (если VPS в РФ), SENTRY_DSN
nano .env
```

`POSTGRES_PASSWORD` лучше сгенерить рандомом: `openssl rand -base64 24`.

## 3. Запуск

```bash
cd /opt/droppy/infra
docker compose up -d --build

# Логи бэкенда
docker compose logs -f backend

# Проверить, что Caddy выписал сертификат
docker compose logs caddy | grep -i "certificate obtained"
```

Миграции прогоняются автоматически в command бэкенда.

## 4. Mini App

Mini App собирается Docker Compose и отдаётся Caddy на корне `API_DOMAIN`.
API доступен на том же домене по `/api/v1`, поэтому для фронта достаточно:

```
VITE_API_BASE_URL=/api/v1
MINIAPP_URL=https://app.droppy.ru
CORS_ORIGINS=https://app.droppy.ru
```

## 5. Бот в @BotFather

```
/setmenubutton → URL = https://<API_DOMAIN>
/setdescription
/setabouttext
/setcommands  →  list - Мои подписки
                 help - Что я умею
                 start - Начать заново
```

## 6. Дымовой тест

1. `/start` боту → должен ответить и показать кнопку Mini App.
2. Прислать ссылку на товар WB или его артикул → должен добавить.
3. `/list` → список товаров.
4. Открыть Mini App → должен показать дашборд.
5. Зайти в карточку товара → ввести таргетную цену, переключить «уведомлять при −5%», выйти-зайти — настройки сохраняются.
6. В `Settings` → переключить тумблер «алерты» — должно сохраниться.

## Обновление кода

После merge в `main` GitHub Actions workflow `deploy-production` автоматически:

1. прогоняет backend lint/tests и Mini App typecheck/build;
2. подключается к VPS отдельным deploy-only SSH-ключом;
3. запускает `/usr/local/bin/droppy-deploy`;
4. подтягивает `main`, пересобирает контейнеры и ждёт успешный health-check.

Workflow запускается при изменениях в `apps/backend`, `apps/miniapp`, `infra` или
самом deploy workflow. Landing выкатывается отдельно через Vercel.

В production backend разделён на два контейнера:

- `backend` — FastAPI + Telegram bot polling, без scheduler;
- `worker` — APScheduler price polling и отправка price alerts.

Если API отвечает, но цены не обновляются, смотри `docker compose logs -f worker`.
Если бот или Mini App API не отвечают, смотри `docker compose logs -f backend`.

Для первоначальной настройки установи серверный скрипт:

```bash
install -m 0755 /opt/droppy/infra/scripts/deploy-production.sh /usr/local/bin/droppy-deploy
```

В GitHub Actions должны быть repository secrets:

```text
DROPPY_DEPLOY_HOST
DROPPY_DEPLOY_USER
DROPPY_DEPLOY_SSH_KEY
DROPPY_DEPLOY_KNOWN_HOSTS
```

Публичный ключ для `DROPPY_DEPLOY_SSH_KEY` добавляется в
`/root/.ssh/authorized_keys` с ограничением:

```text
command="/usr/local/bin/droppy-deploy",restrict ssh-ed25519 <public-key> github-actions-droppy-deploy
```

Ручной fallback:

```bash
cd /opt/droppy
git pull --ff-only
cd infra
docker compose up -d --build
```

Миграции прогонятся сами в составе перезапуска бэкенда.

## Бэкап Postgres (минимум)

```bash
install -m 0644 /opt/droppy/infra/systemd/droppy-backup.service /etc/systemd/system/droppy-backup.service
install -m 0644 /opt/droppy/infra/systemd/droppy-backup.timer /etc/systemd/system/droppy-backup.timer
systemctl daemon-reload
systemctl enable --now droppy-backup.timer
systemctl start droppy-backup.service
systemctl status droppy-backup.timer --no-pager
```

Скрипт пишет gzip-бэкап в `/backups/droppy`, проверяет архив через `gzip -t`
и удаляет файлы старше `DROPPY_BACKUP_RETENTION_DAYS` (по умолчанию 14 дней).
Опционально можно синкать во внешнее хранилище через `rclone`, если задать
`DROPPY_BACKUP_RCLONE_DEST`.

## Production hardening

Минимум на VPS:

```bash
apt install -y unattended-upgrades
systemctl enable --now unattended-upgrades

cat >/etc/docker/daemon.json <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "5"
  }
}
EOF
systemctl restart docker
cd /opt/droppy/infra && docker compose up -d

install -m 0755 /opt/droppy/infra/scripts/healthcheck.sh /usr/local/bin/droppy-health
/usr/local/bin/droppy-health
```

UFW должен оставлять открытыми только `22/tcp`, `80/tcp`, `443/tcp`.
Для внешнего мониторинга подключить UptimeRobot/Better Stack к `/health`.

Для более полного server-side мониторинга установи:

```bash
install -m 0644 /opt/droppy/infra/systemd/droppy-monitor.service /etc/systemd/system/droppy-monitor.service
install -m 0644 /opt/droppy/infra/systemd/droppy-monitor.timer /etc/systemd/system/droppy-monitor.timer
systemctl daemon-reload
systemctl enable --now droppy-monitor.timer
systemctl start droppy-monitor.service
systemctl status droppy-monitor.timer --no-pager
```

Скрипт проверяет HTTP, все production containers, Postgres, свежесть последнего
бэкапа и заполнение диска. Таймер запускает его каждые 5 минут. Смотреть логи:

```bash
journalctl -u droppy-monitor.service -n 100 --no-pager
```

Для Telegram-алертов создай root-only env file:

```bash
cat >/etc/droppy-monitor.env <<'EOF'
DROPPY_MONITOR_ALERT_BOT_TOKEN=123456:telegram-bot-token
DROPPY_MONITOR_ALERT_CHAT_ID=123456789
EOF
chmod 600 /etc/droppy-monitor.env
systemctl restart droppy-monitor.service
```

Monitor отправляет первый alert по новой причине сбоя, не спамит повторы того
же сбоя и отправляет recovery-сообщение после восстановления.

Минимальный authenticated load smoke для API:

```bash
cd /opt/droppy/apps/backend
DROPPY_LOAD_BASE_URL=https://186-246-28-195.nip.io \
DROPPY_LOAD_BOT_TOKEN="$BOT_TOKEN" \
DROPPY_LOAD_USER_ID=999001 \
DROPPY_LOAD_REQUESTS=50 \
DROPPY_LOAD_CONCURRENCY=10 \
uv run python scripts/api_load_smoke.py
```

Для регулярного мониторинга используй отдельный тестовый Telegram ID, чтобы не
смешивать smoke-запросы с обычным пользователем.

## Восстановление БД из бэкапа

```bash
gunzip -c /backups/droppy-2026-05-25.sql.gz | docker exec -i droppy-postgres psql -U droppy droppy
```

## Проверка восстановления бэкапа

Периодически проверяй, что последний бэкап реально восстанавливается в чистый
Postgres. Скрипт поднимает временный контейнер и не трогает production volume:

```bash
install -m 0755 /opt/droppy/infra/scripts/restore-drill.sh /usr/local/bin/droppy-restore-drill
/usr/local/bin/droppy-restore-drill
```

Ожидаемый результат: `restore_drill_ok backup=/backups/droppy/droppy-....sql.gz`.

## Откат деплоя

```bash
cd /opt/droppy
git log --oneline -5    # найти SHA рабочего коммита
git checkout <sha>
cd infra && docker compose up -d --build
```

Если новая миграция сломала схему — сначала откатить миграцию через `uv run alembic downgrade -1` (внутри контейнера бэкенда), потом откатывать код.
