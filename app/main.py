"""Punto de entrada del backend de Argos."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_gemini_flash_model, get_gemini_live_model, is_argos_mock
from app.db.init import init_db
from app.routers import diagnostico, diagnosticos, live, maestros, pasaporte


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # TODO: inicializar aquí clientes compartidos (google-genai, DuckDB, etc.)
    yield


app = FastAPI(
    title="Argos API",
    description="Backend de Argos: guía por voz y cámara para gasfiteros, electricistas y albañiles.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS abierto para la hackathon.
# TODO: restringir allow_origins antes de cualquier despliegue real.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(live.router)
app.include_router(diagnostico.router)
app.include_router(diagnosticos.router)
app.include_router(pasaporte.router)
app.include_router(maestros.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/health", tags=["health"])
def health_v1() -> dict[str, object]:
    """Salud del backend con los modelos en uso (T53).

    Responde el mismo contrato que la app usa en su modo mock (`ok`, `mock`, `modelos`)
    para que `checkHealth()` no cambie de forma al apuntar al backend real. No exige
    `X-Argos-Key`: sirve como sonda de vida al exponer el backend con ngrok.
    """
    return {
        "ok": True,
        "mock": is_argos_mock(),
        "modelos": {
            "flash": get_gemini_flash_model(),
            "live": get_gemini_live_model(),
        },
    }
