"""Punto de entrada del backend de Argos.

Rutas bajo /v1 segun el plan maestro, seccion 7. Todas exigen X-Argos-Key
salvo /v1/health, que sirve para comprobar que el servidor esta vivo.
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.data.db import init_db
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
    init_db()
    # TODO: inicializar aqui los clientes compartidos (google-genai, DuckDB).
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
