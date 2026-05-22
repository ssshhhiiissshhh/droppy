# Droppy

> Telegram Mini App для мониторинга цен на маркетплейсах. MVP — Wildberries.

## Структура

```
apps/
  backend/     Python (FastAPI + aiogram + APScheduler) — бот, API, воркер опроса цен
  miniapp/     React + Vite + TS + Tailwind — Telegram Mini App
  landing/     Astro — публичный лэндинг
infra/         docker-compose для прода и локального dev
docs/          Архитектура, план фич
.github/       CI/CD пайплайны
```

Подробнее: [docs/01-feature-plan.md](docs/01-feature-plan.md) и [docs/02-architecture.md](docs/02-architecture.md).

## Быстрый старт (локальный dev)

### Что должно быть установлено

- Python 3.12+ и [uv](https://docs.astral.sh/uv/)
- Node.js 22+ и npm
- Docker Desktop (для Postgres локально)

### Первый запуск

```bash
# 1. Конфигурация
cp infra/.env.example .env       # потом отредактируй BOT_TOKEN и т.д.

# 2. Postgres в Docker
make dev-db

# 3. Backend
cd apps/backend
uv sync
uv run alembic upgrade head
uv run python -m marketmon.app

# 4. Mini App (в новом терминале)
cd apps/miniapp
npm install
npm run dev

# 5. Landing (опционально, в новом терминале)
cd apps/landing
npm install
npm run dev
```

## Команды

| Команда | Что делает |
|---|---|
| `make dev-db` | Postgres в docker-compose для локальной разработки |
| `make backend` | Запуск бэкенда в dev-режиме |
| `make miniapp` | Vite dev-сервер mini app |
| `make landing` | Astro dev-сервер лэндинга |
| `make test` | Тесты бэкенда |
| `make lint` | Линтеры по всем проектам |

## Деплой

- **Бэкенд:** docker-compose на VPS, GitHub Actions автодеплоит при push в `main`
- **Mini App + Landing:** автодеплой на Vercel при push в `main`

Подробнее в `docs/02-architecture.md`.
