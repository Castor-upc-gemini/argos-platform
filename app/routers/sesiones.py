"""Sesiones del Modo en Vivo (T07, plan seccion 7.2).

POST /v1/sesiones              crea la sesion y entrega config_live a la app
POST /v1/sesiones/{id}/cerrar  cierra la sesion y arma el resumen (lo usa el Pasaporte, P1)

La configuracion del Live (modelo, prompt, declaracion de tools) la sirve este
router para poder ajustar el prompt sin recompilar la app.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.agents.prompts.live import SYSTEM_INSTRUCTION, TOOLS
from app.config import settings
from app.data.db import ahora_iso, conexion, nuevo_id
from app.schemas.sesiones import (
    AlertaResumen,
    ConfigLive,
    CrearSesionRequest,
    CrearSesionResponse,
    CerrarSesionResponse,
    PasoResumen,
)
from app.data.pasaporte import maestro_de_la_sesion
from app.safety.vigia import reiniciar_enfriamiento

router = APIRouter(prefix="/v1/sesiones", tags=["sesiones"])


def _no_encontrada(sesion_id: str) -> HTTPException:
    return HTTPException(
        status_code=404,
        detail={
            "error": {
                "codigo": "SESION_NO_ENCONTRADA",
                "mensaje": f"No existe la sesion {sesion_id}.",
            }
        },
    )


@router.post("", response_model=CrearSesionResponse)
def crear_sesion(peticion: CrearSesionRequest) -> CrearSesionResponse:
    """Crea la sesion y devuelve todo lo que la app necesita para abrir el Live."""
    sesion_id = nuevo_id("ses")
    maestro_id = maestro_de_la_sesion(peticion.perfil, peticion.maestro_id)
    with conexion() as con:
        con.execute(
            "INSERT INTO sesiones (id, perfil, fuente_camara, tarea, creada_en, maestro_id)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                sesion_id,
                peticion.perfil,
                peticion.fuente_camara,
                peticion.tarea,
                ahora_iso(),
                maestro_id,
            ),
        )
    return CrearSesionResponse(
        sesion_id=sesion_id,
        config_live=ConfigLive(
            modelo=settings.gemini_live_model,
            system_instruction=SYSTEM_INSTRUCTION,
            tools=TOOLS,
        ),
    )


def _resumir(tarea: str | None, pasos: list[PasoResumen], normas: list[str]) -> str:
    """Arma el resumen de la sesion sin llamar a ningun modelo.

    Es a proposito: cerrar la sesion no puede depender de la red ni de una cuota.
    Si el cierre falla, el maestro pierde la constancia de un trabajo que ya hizo.
    """
    base = (tarea or "Trabajo asistido").strip().rstrip(".")
    if not pasos:
        return f"{base}. Sesion sin pasos registrados."
    trozo = f"{base}. {len(pasos)} paso{'s' if len(pasos) != 1 else ''} registrado"
    trozo += "s" if len(pasos) != 1 else ""
    if normas:
        trozo += f", con consulta a {', '.join(normas)}"
    return trozo + "."


@router.post("/{sesion_id}/cerrar", response_model=CerrarSesionResponse)
def cerrar_sesion(sesion_id: str) -> CerrarSesionResponse:
    """Cierra la sesion y arma el resumen con los pasos y alertas registrados."""
    with conexion() as con:
        fila = con.execute(
            "SELECT id, tarea, creada_en, cerrada_en FROM sesiones WHERE id = ?", (sesion_id,)
        ).fetchone()
        if fila is None:
            raise _no_encontrada(sesion_id)

        pasos = [
            PasoResumen(
                numero=p["numero"],
                descripcion=p["descripcion"],
                norma_codigo=p["norma_codigo"],
                ts=p["ts"],
            )
            for p in con.execute(
                "SELECT numero, descripcion, norma_codigo, ts FROM pasos"
                " WHERE sesion_id = ? ORDER BY numero",
                (sesion_id,),
            )
        ]
        alertas = [
            AlertaResumen(motivo=a["motivo"], origen=a["origen"], ts=a["ts"])
            for a in con.execute(
                "SELECT motivo, origen, ts FROM alertas WHERE sesion_id = ? ORDER BY ts",
                (sesion_id,),
            )
        ]

        # Normas unicas, en el orden en que se consultaron.
        normas: list[str] = []
        for p in pasos:
            if p.norma_codigo and p.norma_codigo not in normas:
                normas.append(p.norma_codigo)

        # Cerrar dos veces no debe mover la hora de cierre ni la duracion.
        cerrada_en = fila["cerrada_en"] or ahora_iso()
        resumen = _resumir(fila["tarea"], pasos, normas)
        con.execute(
            "UPDATE sesiones SET cerrada_en = ?, resumen = ? WHERE id = ?",
            (cerrada_en, resumen, sesion_id),
        )

    duracion = int(
        (
            datetime.fromisoformat(cerrada_en) - datetime.fromisoformat(fila["creada_en"])
        ).total_seconds()
    )
    reiniciar_enfriamiento(sesion_id)

    return CerrarSesionResponse(
        sesion_id=sesion_id,
        duracion_s=max(duracion, 0),
        resumen=resumen,
        pasos=pasos,
        normas=normas,
        alertas=alertas,
    )
