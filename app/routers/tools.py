"""Tools que el modelo Live llama por function calling — plan seccion 7.3.

POST /v1/tools/consultar_norma      -> app/rag/file_search.py   (RAG sobre el RNE)
POST /v1/tools/riesgo_estadistico   -> app/data/mtpe.py         (DuckDB sobre el CSV del MTPE)
POST /v1/tools/registrar_paso       -> app/data/db.py           (SQLite)
POST /v1/tools/lanzar_alerta        -> se registra aqui; la pantalla roja la dispara la app primero
"""

from fastapi import APIRouter, HTTPException, status

from app.data.db import ahora_iso, conexion, nuevo_id
from app.data.mtpe import DatosNoDisponibles, riesgo_estadistico
from app.rag.file_search import StoreNoConfigurado, consultar_norma
from app.schemas.tools import (
    ConsultarNormaRequest,
    ConsultarNormaResponse,
    LanzarAlertaRequest,
    LanzarAlertaResponse,
    RegistrarPasoRequest,
    RegistrarPasoResponse,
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


def _exigir_sesion(con, sesion_id: str) -> None:
    """La sesion tiene que existir: un paso huerfano no sirve para la constancia."""
    if con.execute("SELECT 1 FROM sesiones WHERE id = ?", (sesion_id,)).fetchone() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "codigo": "SESION_NO_ENCONTRADA",
                    "mensaje": f"No existe la sesion {sesion_id}.",
                }
            },
        )


@router.post("/registrar_paso", response_model=RegistrarPasoResponse)
def tool_registrar_paso(peticion: RegistrarPasoRequest) -> RegistrarPasoResponse:
    """Guarda un paso completado por el maestro (T07). Alimenta el Pasaporte."""
    paso_id = nuevo_id("pas")
    with conexion() as con:
        _exigir_sesion(con, peticion.sesion_id)
        # Si el modelo repite el mismo numero de paso, gana el ultimo: es una
        # correccion, no un paso nuevo. Duplicarlo ensuciaria la constancia.
        con.execute(
            "DELETE FROM pasos WHERE sesion_id = ? AND numero = ?",
            (peticion.sesion_id, peticion.numero),
        )
        con.execute(
            "INSERT INTO pasos (id, sesion_id, numero, descripcion, norma_codigo, ts)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                paso_id,
                peticion.sesion_id,
                peticion.numero,
                peticion.descripcion,
                peticion.norma_codigo,
                ahora_iso(),
            ),
        )
    return RegistrarPasoResponse(ok=True, paso_id=paso_id)


@router.post("/lanzar_alerta", response_model=LanzarAlertaResponse)
def tool_lanzar_alerta(peticion: LanzarAlertaRequest) -> LanzarAlertaResponse:
    """Registra una alerta de peligro (T07).

    La pantalla roja la dispara la app ANTES de llamar aqui (tabla 7.3): esto es
    el registro, no el aviso. Si esta llamada falla, el maestro ya vio la alerta.
    """
    alerta_id = nuevo_id("ale")
    with conexion() as con:
        _exigir_sesion(con, peticion.sesion_id)
        con.execute(
            "INSERT INTO alertas (id, sesion_id, nivel, motivo, origen, ts)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                alerta_id,
                peticion.sesion_id,
                peticion.nivel,
                peticion.motivo,
                peticion.origen,
                ahora_iso(),
            ),
        )
    return LanzarAlertaResponse(ok=True, alerta_id=alerta_id)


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
