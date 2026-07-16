from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.schemas.health import HealthResponse, LivenessResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(status="healthy")


@router.get("/health/live", response_model=LivenessResponse)
async def liveness_check() -> LivenessResponse:
    return LivenessResponse(status="alive")


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_check(response: Response) -> ReadinessResponse:
    settings = get_settings()
    components: dict[str, str] = {
        "configuration": "ok",
        "redis": "disabled" if not settings.redis_url else "ok",
        "storage": "ok" if settings.supabase_documents_bucket else "missing",
    }

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        components["database"] = "ok"
    except Exception:
        components["database"] = "error"

    if settings.app_env.lower() == "production":
        if not settings.backend_cors_origins or "*" in settings.backend_cors_origins:
            components["configuration"] = "error"
        if not settings.resolved_supabase_jwt_issuer or not settings.resolved_supabase_jwks_url:
            components["auth"] = "missing"
        else:
            components["auth"] = "ok"

    ready = all(value in {"ok", "disabled"} for value in components.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if ready else "not_ready",
        components=components,
    )
