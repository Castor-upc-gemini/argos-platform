"""Maestros cercanos (P1) — plan seccion 7.6.

GET /v1/maestros?categoria=electricidad

Datos FICTICIOS y rotulados como tales: la respuesta lleva datos_de_demostracion=true
y cada maestro es_ficticio=true (plan seccion 4, regla 4).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/v1/maestros", tags=["maestros"])

# TODO T24 (Edu, P1): GET /v1/maestros con datos ficticios en SQLite.
