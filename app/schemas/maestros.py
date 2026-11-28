"""Esquemas Pydantic para maestros cercanos de demostración (plan.md §7.6)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.diagnostico import MaestroSugerido


class MaestrosDemoResponse(BaseModel):
    datos_de_demostracion: Literal[True] = True
    maestros: list[MaestroSugerido] = Field(default_factory=list)
