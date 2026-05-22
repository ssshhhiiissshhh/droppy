.PHONY: help dev-db backend miniapp landing test lint build deploy

help:
	@echo "Droppy — команды разработки"
	@echo ""
	@echo "  make dev-db       Запустить Postgres в docker-compose для dev"
	@echo "  make backend      Запустить бэкенд (бот + API + worker) локально"
	@echo "  make miniapp      Запустить Vite dev-сервер mini app"
	@echo "  make landing      Запустить Astro dev-сервер лэндинга"
	@echo "  make test         Прогнать тесты бэкенда"
	@echo "  make lint         Линтеры по всем проектам"
	@echo "  make build        Собрать production-образы"

dev-db:
	docker compose -f infra/docker-compose.dev.yml up -d

backend:
	cd apps/backend && uv run python -m marketmon.app

miniapp:
	cd apps/miniapp && npm run dev

landing:
	cd apps/landing && npm run dev

test:
	cd apps/backend && uv run pytest -v

lint:
	cd apps/backend && uv run ruff check . && uv run ruff format --check .
	cd apps/miniapp && npm run typecheck
	cd apps/landing && npm run typecheck

build:
	docker compose -f infra/docker-compose.yml build
