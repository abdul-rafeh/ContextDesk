from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.answers import router as answer_router
from app.api.v1.auth import router as auth_router
from app.api.v1.conversations import router as conversation_router
from app.api.v1.documents import router as document_router
from app.api.v1.health import router as health_router
from app.api.v1.operations import router as operations_router
from app.api.v1.organization_memberships import router as membership_router
from app.api.v1.organizations import router as organization_router
from app.api.v1.search import router as search_router
from app.api.v1.users import router as user_router
from app.core.config import get_settings
from app.core.database import close_database_connections
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import metrics_registry
from app.core.middleware import request_context_middleware, security_headers_middleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    _ = app
    yield
    await close_database_connections()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings, service="api")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.middleware("http")(request_context_middleware)
    app.middleware("http")(security_headers_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.backend_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router, prefix=settings.api_v1_prefix)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(organization_router, prefix=settings.api_v1_prefix)
    app.include_router(user_router, prefix=settings.api_v1_prefix)
    app.include_router(membership_router, prefix=settings.api_v1_prefix)
    app.include_router(document_router, prefix=settings.api_v1_prefix)
    app.include_router(search_router, prefix=settings.api_v1_prefix)
    app.include_router(answer_router, prefix=settings.api_v1_prefix)
    app.include_router(conversation_router, prefix=settings.api_v1_prefix)
    app.include_router(operations_router, prefix=settings.api_v1_prefix)

    @app.get(settings.metrics_path, include_in_schema=False)
    async def metrics() -> Response:
        if not settings.metrics_enabled:
            return Response(status_code=status.HTTP_404_NOT_FOUND)
        return Response(
            content=metrics_registry.render_prometheus(),
            media_type="text/plain; version=0.0.4",
        )

    return app


app = create_app()
