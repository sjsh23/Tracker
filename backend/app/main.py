"""FastAPI app: settings, CORS, error shape and routes.

Run locally from backend/:  uv run fastapi dev app/main.py
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import close_pool
from app.errors import register_error_handlers
from app.routes import cron, dashboard, health, ingest, review, setup, transactions


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    close_pool()


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast at startup if a required setting is missing
    app = FastAPI(title="Expense tracker API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(ingest.router)
    app.include_router(cron.router)
    app.include_router(setup.router)
    app.include_router(dashboard.router)
    app.include_router(transactions.router)
    app.include_router(review.router)
    return app


app = create_app()
