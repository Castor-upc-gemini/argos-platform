"""Esquemas del Pasaporte del Maestro (T36, plan seccion 7.6).

La forma es la que lee la app en PasaporteResponse.fromJson
(argos-application, lib/core/api/models/sesion_model.dart).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MaestroPasaporte(BaseModel):
    id: str
    nombre: str
    oficio: str
    es_ficticio: bool = True


class TrabajoPasaporte(BaseModel):
    sesion_id: str
    titulo: str
    fecha: str
    normas: list[str] = Field(default_factory=list)
    alertas_atendidas: int = 0
    miniatura_url: str | None = None


class PasaporteResponse(BaseModel):
    maestro: MaestroPasaporte
    # Etiqueta obligatoria: es un portafolio de preparacion, no evidencia oficial.
    etiqueta: str
    aviso: str
    trabajos: list[TrabajoPasaporte]
