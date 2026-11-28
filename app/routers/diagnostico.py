"""Router de diagnóstico.

Aquí irán los endpoints que reciben una foto del problema y la pasan al equipo de
agentes ADK (ver app/agents/orquestador.py).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/diagnostico", tags=["diagnostico"])

# TODO: endpoints por definir
