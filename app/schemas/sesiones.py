"""Esquemas de las sesiones del Modo en Vivo (T07, plan seccion 7.2)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CrearSesionRequest(BaseModel):
    perfil: str = Field(default="maestro", max_length=40)
    fuente_camara: str | None = Field(default=None, max_length=40)
    tarea: str | None = Field(default=None, max_length=300)
    # A quien se le anota la sesion en el Pasaporte (T36). La app de la demo
    # todavia no lo manda: si falta y el perfil es "maestro", va al maestro demo.
    maestro_id: str | None = Field(default=None, max_length=60)


class ConfigLive(BaseModel):
    """Todo lo que la app necesita para abrir la sesion Live.

    El modelo y el prompt los sirve el backend para poder cambiarlos sin
    recompilar la app.
    """

    modelo: str
    system_instruction: str
    tools: list[dict[str, Any]]
    video_fps: int = 1
    idioma: str = "es-PE"


class CrearSesionResponse(BaseModel):
    sesion_id: str
    config_live: ConfigLive


class PasoResumen(BaseModel):
    numero: int
    descripcion: str
    norma_codigo: str | None = None
    ts: str


class AlertaResumen(BaseModel):
    motivo: str
    origen: str  # "modelo" | "vigia"
    ts: str


class CerrarSesionResponse(BaseModel):
    sesion_id: str
    duracion_s: int
    resumen: str
    pasos: list[PasoResumen]
    normas: list[str]
    alertas: list[AlertaResumen]
