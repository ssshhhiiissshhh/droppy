# Локальный запуск — шпаргалка

Папка проекта: `C:\Users\smolk\Projects\Droppy`. Все команды — относительно неё.

## Один раз (после клона)

```powershell
cp infra/.env.example .env                              # создать .env (вписать BOT_TOKEN)
cd apps/backend; uv sync; cd ../..                      # python-зависимости
cd apps/miniapp; npm install; cd ../..                  # зависимости miniapp
cd apps/landing; npm install; cd ../..                  # зависимости лэндинга
```

## Каждый запуск (4 терминала)

```powershell
# терминал 1 — Postgres в Docker (5433, чтобы не конфликтовать с системным)
make dev-db

# терминал 2 — миграции БД (один раз, если схема менялась) + бэкенд
cd apps/backend
uv run alembic upgrade head                             # накатить миграции
uv run python -m marketmon.app                          # бот + FastAPI + воркер опроса цен

# терминал 3 — miniapp (Vite dev-сервер, http://localhost:5173)
cd apps/miniapp
npm run dev

# терминал 4 — лэндинг (Astro dev-сервер, http://localhost:4321) — опционально
cd apps/landing
npm run dev
```

## Полезное

```powershell
make test                                               # тесты бэкенда (pytest)
make lint                                               # ruff + tsc по всем проектам
docker compose -f infra/docker-compose.dev.yml down     # остановить Postgres
docker compose -f infra/docker-compose.dev.yml down -v  # + удалить данные БД

# Подключиться к локальной БД руками
docker exec -it $(docker ps -qf name=droppy) psql -U droppy -d droppy

# Проверить, что бот видит токен (без запуска)
cd apps/backend; uv run python -c "from marketmon.config import settings; print(settings.bot_token[:10] + '...')"
```

## Что где слушает

| Сервис | Порт |
|---|---|
| FastAPI (бэкенд) | `8000` |
| Vite (miniapp) | `5173` |
| Astro (лэндинг) | `4321` |
| Postgres | `5433` |

## Тестирование miniapp вне Telegram

Vite dev-сервер открыть в браузере, в URL добавить `?dev_user=<твой_telegram_id>` — бэкенд в env=dev принимает заголовок `Authorization: dev <id>` без HMAC. Реальный TG-flow проверять через ngrok + `setMenuButton` с https-урлом.
