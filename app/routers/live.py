"""Router de la sesión en vivo (Gemini Live API).

Aquí irán los endpoints que usa la app móvil durante la sesión guiada por voz y cámara,
incluidas las tools que el modelo llama en vivo.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/live", tags=["live"])

# TODO: endpoints por definir
