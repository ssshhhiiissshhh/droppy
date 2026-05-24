# Локальный запуск — шпаргалка

Папка проекта: `C:\Users\smolk\Projects\Droppy`. Все команды — относительно неё, PowerShell.

## Один раз (после клона)

```powershell
cp infra/.env.example .env                              # создать .env (вписать BOT_TOKEN)
cd apps/backend; uv sync; cd ../..                      # python-зависимости
cd apps/miniapp; npm install; cd ../..                  # зависимости miniapp
cd apps/landing; npm install; cd ../..                  # зависимости лэндинга
```

## Каждый запуск (5 терминалов)

Telegram требует **HTTPS** для mini app — поэтому Vite (5173) обязательно прокидываем через ngrok. Зарезервированный домен (`donation-antiques-cargo.ngrok-free.dev`) уже прописан в `apps/backend/.env::MINIAPP_URL`, его нужно поднять каждый раз.

```powershell
# терминал 1 — Postgres в Docker (5433)
docker compose -f infra/docker-compose.dev.yml up -d

# терминал 2 — миграции (если схема менялась) + бэкенд (бот + API + воркер)
cd apps/backend
uv run alembic upgrade head
uv run python -m marketmon.app

# терминал 3 — miniapp (Vite, http://localhost:5173)
cd apps/miniapp
npm run dev

# терминал 4 — ngrok-туннель на Vite (фиксированный домен)
ngrok http 5173 --domain=donation-antiques-cargo.ngrok-free.dev

# терминал 5 — лэндинг (Astro, http://localhost:4321) — опционально
cd apps/landing
npm run dev
```

После старта ngrok mini app откроется по https-домену из бота или напрямую: `https://donation-antiques-cargo.ngrok-free.dev`.

Если ERR_NGROK_3200 — значит ngrok-процесс не запущен (терминал 4).

## VPN / прокси для бота

`api.telegram.org` блокируется RKN для российских IP, поэтому без VPN бот молчит. Чтобы можно было разрабатывать без VPN, в `apps/backend/.env` есть `BOT_PROXY`:

```env
# HTTP-прокси
BOT_PROXY=http://user:pass@host:port

# или SOCKS5 (нужен aiohttp-socks, уже в зависимостях)
BOT_PROXY=socks5://user:pass@host:port
```

Если поле пустое — бот ходит напрямую. На VPS вне РФ оставлять пустым.

## Полезное

```powershell
# Тесты бэкенда
cd apps/backend; uv run pytest -v; cd ../..

# Линтеры (как в CI)
cd apps/backend; uv run ruff check .; uv run ruff format --check .; cd ../..
cd apps/miniapp; npm run typecheck; cd ../..
cd apps/landing; npm run typecheck; cd ../..

# Остановить Postgres
docker compose -f infra/docker-compose.dev.yml down

# + удалить данные БД (полный сброс)
docker compose -f infra/docker-compose.dev.yml down -v

# Подключиться к локальной БД psql'ом
docker exec -it $(docker ps -qf name=droppy) psql -U droppy -d droppy

# Проверить, что бот видит токен (без запуска)
cd apps/backend; uv run python -c "from marketmon.config import settings; print(settings.bot_token[:10] + '...')"; cd ../..

# Снять зависший index.lock в .git (бывает после краша редактора/IDE)
del .git\index.lock
```

## Что где слушает

| Сервис | Порт | URL |
|---|---|---|
| FastAPI (бэкенд) | `8000` | http://localhost:8000 |
| Vite (miniapp) | `5173` | http://localhost:5173 |
| ngrok → Vite | — | https://donation-antiques-cargo.ngrok-free.dev |
| Astro (лэндинг) | `4321` | http://localhost:4321 |
| Postgres | `5433` | postgresql://droppy:droppy@127.0.0.1:5433/droppy |

## Тестирование miniapp вне Telegram

Открыть в браузере `http://localhost:5173/?dev_user=<твой_telegram_id>` — бэкенд в env=dev принимает `Authorization: dev <id>` без HMAC. Реальный TG-flow — через ngrok-домен внутри Telegram.
