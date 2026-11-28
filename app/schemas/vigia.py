"""Esquemas del vigia de peligro (T08, plan seccion 7.4)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FrameRequest(BaseModel):
    sesion_id: str = Field(max_length=64)
    frame_jpeg_base64: str = Field(min_length=1)
    ts: str | None = None


class DeteccionSalida(BaseModel):
    llave_estado: str  # "arriba" | "abajo" | "no_visible"
    mano_cerca_cables: bool
    objeto_metalico_cerca: bool
    confianza: float


class FrameResponse(BaseModel):
    alerta: bool
    nivel: str  # "ALTO" | "OK"
    motivo: str
    deteccion: DeteccionSalida
    latencia_ms: int
