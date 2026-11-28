"""Punto de entrada del backend de Argos."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
