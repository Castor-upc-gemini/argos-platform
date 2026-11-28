"""Pasaporte del Maestro (P1) — plan seccion 7.6.

GET /v1/pasaporte/{maestro_id}

Se presenta como PORTAFOLIO DE PREPARACION para la certificacion de competencias
del MTPE, nunca como evidencia oficial: la certificacion la otorgan centros
autorizados por el MTPE.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/v1/pasaporte", tags=["pasaporte"])

# TODO T36 (Eduardo, P1): armar el pasaporte sobre las sesiones guardadas.
