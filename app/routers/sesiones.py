"""Sesiones del Modo en Vivo — plan seccion 7.2.

POST /v1/sesiones            crea la sesion y entrega config_live a la app
POST /v1/sesiones/{id}/cerrar  cierra la sesion y arma el resumen (lo usa el Pasaporte, P1)

La configuracion del Live (modelo, system_instruction, declaracion de tools) la sirve
este router para poder ajustar el prompt sin recompilar la app.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/v1/sesiones", tags=["sesiones"])

# TODO T07 (Esteban): implementar ambos endpoints segun el contrato de 7.2.
