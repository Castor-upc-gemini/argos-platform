"""Vigia de peligro — plan seccion 7.4.

POST /v1/vigia/frame: la app manda 1 cuadro/s mientras el Modo en Vivo esta activo.
Gemini Flash devuelve JSON estructurado y la REGLA EN CODIGO (app/safety/vigia.py)
decide el ALTO. La alerta no depende de que el modelo Live decida hablar: este es
el camino que garantiza la demo.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/v1/vigia", tags=["vigia"])

# TODO T08 (Esteban): POST /frame con Gemini Flash y salida estructurada.
