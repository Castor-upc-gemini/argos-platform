"""GET /v1/health — plan seccion 7.1."""

from fastapi import APIRouter

from app.config import get_gemini_flash_model, get_gemini_live_model, is_argos_mock

router = APIRouter(prefix="/v1", tags=["health"])


@router.get("/health")
def health() -> dict:
    """Salud del backend con los modelos en uso (T53).

    Responde el mismo contrato que la app usa en su modo mock (`ok`, `mock`, `modelos`)
    para que `checkHealth()` no cambie de forma al apuntar al backend real. No exige
    `X-Argos-Key`: sirve como sonda de vida al exponer el backend con ngrok.

    Lee los valores con los `get_*` de config y no con `settings` directo, para que una
    variable de entorno puesta despues de importar el modulo se refleje aqui.
    """
    return {
        "ok": True,
        "mock": is_argos_mock(),
        "modelos": {
            "flash": get_gemini_flash_model(),
            "live": get_gemini_live_model(),
        },
    }
