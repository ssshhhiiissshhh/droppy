FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# uv ставится бинарником из официального образа
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv

WORKDIR /app

# Сначала зависимости (для кэширования слоя)
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-install-project

# Затем код
COPY src ./src
COPY alembic.ini ./
RUN uv sync --frozen

EXPOSE 8000

CMD ["uv", "run", "python", "-m", "marketmon.app"]
