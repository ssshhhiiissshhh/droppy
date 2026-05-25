# Деплой Droppy на VPS — шпаргалка

Что получается на выходе: бэкенд (бот + API + воркер) + Postgres + Caddy (HTTPS) на одном VPS; miniapp и landing — на Vercel.

## 0. Подготовка

- VPS: 1 vCPU / 1 GB RAM / 20 GB SSD, Ubuntu 22.04, **не-РФ IP** (либо РФ + рабочий `BOT_PROXY`).
- Домен: например `api.droppy.ru`. Прописать A-record на IP VPS.
- На Vercel должны быть задеплоены `apps/miniapp` и `apps/landing` (можно сделать параллельно с этим).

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

## 4. Vercel — miniapp и landing

В Vercel Project Settings → Environment Variables для **miniapp**:

```
VITE_API_BASE_URL=https://api.droppy.ru/api/v1
VITE_BOT_USERNAME=droppy_poppy_bot
```

(подставить свой `API_DOMAIN`).

Передеплоить через "Redeploy" — env var применяется на сборке.

## 5. Бот в @BotFather

```
/setmenubutton → URL = https://<miniapp на vercel>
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
