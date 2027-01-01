from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings, redact_secret
from app.database import init_db
from app.routes import health, invoices


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.ensure_directories()
    init_db(settings.db_file)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "City Council AI-powered invoice extraction, validation, fraud screening, "
            "and human approval workflow API."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def safe_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        safe_msg = redact_secret(str(exc), settings.gemini_api_key)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {safe_msg}"},
        )

    app.include_router(health.router)
    app.include_router(invoices.router)
    return app


app = create_app()
