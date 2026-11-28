"""Punto de entrada del backend de Argos.

Rutas bajo /v1 segun el plan maestro, seccion 7. Todas exigen X-Argos-Key
salvo /v1/health, que sirve para comprobar que el servidor esta vivo.
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.data.db import init_db
from app.data.maestros import init_maestros
from app.routers import (
    diagnosticos,
    health,
    maestros,
    pasaporte,
    sesiones,
    tools,
    vigia,
)
from app.seguridad_api import verificar_api_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Dos conjuntos de tablas sobre el mismo SQLite: sesiones/pasos/alertas (7.2 y 7.3)
    # y los maestros de demostracion (7.6). Ambos init son idempotentes.
    init_db()
    init_maestros()
    yield


app = FastAPI(
    title="Argos API",
    description="Backend de Argos: guia por voz y camara para gasfiteros, electricistas y albaniles.",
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

# /v1/health va sin clave: es el chequeo de vida que se usa desde el celular.
app.include_router(health.router)

# El resto exige X-Argos-Key.
protegido = [Depends(verificar_api_key)]
app.include_router(sesiones.router, dependencies=protegido)
app.include_router(tools.router, dependencies=protegido)
app.include_router(vigia.router, dependencies=protegido)
app.include_router(diagnosticos.router, dependencies=protegido)
app.include_router(pasaporte.router, dependencies=protegido)
app.include_router(maestros.router, dependencies=protegido)


@app.get("/health", tags=["health"])
def health_raiz() -> dict[str, str]:
    """Sonda de vida en la raiz, sin clave y sin tocar Gemini.

    Se mantiene junto a /v1/health porque es la que se usa al exponer el backend con
    ngrok para comprobar que el tunel esta en pie (ver scripts/exponer.sh).
    """
    return {"status": "ok"}
