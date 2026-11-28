"""Tools que el modelo Live llama por function calling — plan seccion 7.3.

POST /v1/tools/consultar_norma      -> app/rag/file_search.py   (RAG sobre el RNE)
POST /v1/tools/riesgo_estadistico   -> app/data/mtpe.py         (DuckDB sobre el CSV del MTPE)
POST /v1/tools/registrar_paso       -> app/data/db.py           (SQLite)
POST /v1/tools/lanzar_alerta        -> se registra aqui; la pantalla roja la dispara la app primero
"""

from fastapi import APIRouter, HTTPException, status

from app.data.mtpe import DatosNoDisponibles, riesgo_estadistico
from app.rag.file_search import StoreNoConfigurado, consultar_norma
from app.schemas.tools import (
    ConsultarNormaRequest,
    ConsultarNormaResponse,
    RiesgoEstadisticoRequest,
    RiesgoEstadisticoResponse,
)

router = APIRouter(prefix="/v1/tools", tags=["tools"])


@router.post("/riesgo_estadistico", response_model=RiesgoEstadisticoResponse)
def tool_riesgo_estadistico(
    peticion: RiesgoEstadisticoRequest,
) -> RiesgoEstadisticoResponse:
    """Cifras de accidentes mortales del MTPE para una actividad (T32)."""
    try:
        datos = riesgo_estadistico(peticion.actividad, peticion.sector)
    except DatosNoDisponibles as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": {"codigo": "DATOS_NO_DISPONIBLES", "mensaje": str(e)}},
        ) from e
    return RiesgoEstadisticoResponse(**datos)


# TODO T07 (Esteban): registrar_paso y lanzar_alerta.


@router.post("/consultar_norma", response_model=ConsultarNormaResponse)
def tool_consultar_norma(peticion: ConsultarNormaRequest) -> ConsultarNormaResponse:
    """Pasaje literal del RNE que responde a la consulta (T29)."""
    try:
        datos = consultar_norma(peticion.consulta, peticion.codigo_norma)
    except StoreNoConfigurado as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": {"codigo": "RAG_NO_CONFIGURADO", "mensaje": str(e)}},
        ) from e
    return ConsultarNormaResponse(**datos)
