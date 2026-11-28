"""Pasaporte del Maestro (P1) — plan seccion 7.6.

GET /v1/pasaporte/{maestro_id}

Se presenta como PORTAFOLIO DE PREPARACION para la certificacion de competencias
del MTPE, nunca como evidencia oficial: la certificacion la otorgan centros
autorizados por el MTPE.
"""

from fastapi import APIRouter, HTTPException, status

from app.data.pasaporte import armar_pasaporte
from app.schemas.pasaporte import PasaporteResponse

router = APIRouter(prefix="/v1/pasaporte", tags=["pasaporte"])


@router.get("/{maestro_id}", response_model=PasaporteResponse)
def obtener_pasaporte(maestro_id: str) -> PasaporteResponse:
    """Trabajos guiados del maestro, armados con sus sesiones cerradas (T36)."""
    pasaporte = armar_pasaporte(maestro_id)
    if pasaporte is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "codigo": "MAESTRO_NO_ENCONTRADO",
                    "mensaje": f"No existe el maestro {maestro_id}.",
                }
            },
        )
    return PasaporteResponse(**pasaporte)
