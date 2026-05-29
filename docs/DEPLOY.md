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

```bash
cd /opt/droppy
git pull
cd infra
docker compose up -d --build
```

Миграции прогонятся сами в составе перезапуска бэкенда.

## Бэкап Postgres (минимум)

```bash
# /etc/cron.daily/droppy-backup
mkdir -p /backups
docker exec droppy-postgres pg_dump -U droppy droppy | gzip > /backups/droppy-$(date +%F).sql.gz
find /backups -name 'droppy-*.sql.gz' -mtime +7 -delete
```

Не забыть `chmod +x /etc/cron.daily/droppy-backup`. Опционально — синкать в S3.

## Восстановление БД из бэкапа

```bash
gunzip -c /backups/droppy-2026-05-25.sql.gz | docker exec -i droppy-postgres psql -U droppy droppy
```

## Откат деплоя

```bash
cd /opt/droppy
git log --oneline -5    # найти SHA рабочего коммита
git checkout <sha>
cd infra && docker compose up -d --build
```

Если новая миграция сломала схему — сначала откатить миграцию через `uv run alembic downgrade -1` (внутри контейнера бэкенда), потом откатывать код.
