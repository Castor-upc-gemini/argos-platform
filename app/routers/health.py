"""GET /v1/health — plan seccion 7.1."""

from fastapi import APIRouter

from app.config import settings

router = APIRouter(prefix="/v1", tags=["health"])


@router.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "mock": settings.argos_mock,
        "modelos": {
            "flash": settings.gemini_flash_model,
            "live": settings.gemini_live_model,
        },
    }
