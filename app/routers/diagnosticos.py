"""Diagnostico multimodal — plan seccion 7.5.

POST /v1/diagnosticos (multipart): foto, video (max 30 s, 20 MB) o audio.
Pasa por el agente raiz (app/agents/diagnostico_agent.py) y DESPUES por
app/safety/rules.py, que puede forzar el semaforo a rojo.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/v1/diagnosticos", tags=["diagnosticos"])

# TODO T20 (Edu): multipart con limites de tamano y duracion.
