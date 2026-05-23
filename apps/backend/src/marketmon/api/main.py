"""FastAPI приложение, собранное из роутов."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from marketmon.api.routes import dashboard, health, me, products, subscriptions
from marketmon.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title="Droppy API",
        version="0.1.0",
        docs_url="/docs" if settings.env == "dev" else None,
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(dashboard.router, prefix="/api/v1")
    app.include_router(products.router, prefix="/api/v1")
    app.include_router(subscriptions.router, prefix="/api/v1")
    app.include_router(me.router, prefix="/api/v1")

    return app
