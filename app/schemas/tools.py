"""Esquemas de las tools del Live (plan seccion 7.3)."""

from pydantic import BaseModel, Field


class RiesgoEstadisticoRequest(BaseModel):
    actividad: str = Field(
        description="Que se esta haciendo, por ejemplo 'trabajo electrico en vivienda'.",
        min_length=2,
        max_length=300,
    )
    sector: str | None = Field(
        default=None,
        description="Opcional, actividad economica, por ejemplo 'construccion'.",
        max_length=120,
    )


class DesgloseItem(BaseModel):
    categoria: str
    casos: int


class EnfermedadesOcupacionales(BaseModel):
    """Dato extra de P1 (T35). Solo viene cuando la peticion trae `sector`."""

    sector: str
    periodo: str
    total_casos: int
    desglose: list[DesgloseItem]
    fuente: str
    licencia: str


class RiesgoEstadisticoResponse(BaseModel):
    actividad: str
    periodo: str
    # None cuando la actividad no se pudo asociar a ninguna categoria del dataset:
    # es "no hay dato", no "hay cero". No asumir que el riesgo es nulo.
    total_accidentes_mortales: int | None
    desglose: list[DesgloseItem]
    fuente: str
    licencia: str
    nota: str | None = None
    enfermedades_ocupacionales: EnfermedadesOcupacionales | None = None


class ConsultarNormaRequest(BaseModel):
    consulta: str = Field(
        description="Que se necesita saber de la norma, en lenguaje natural.",
        min_length=3,
        max_length=500,
    )
    codigo_norma: str | None = Field(
        default=None,
        description="Opcional, para acotar: EM.010 | IS.010 | E.070.",
        max_length=16,
    )


class ResultadoNorma(BaseModel):
    codigo: str
    titulo: str
    # Texto LITERAL del fragmento recuperado, no una parafrasis del modelo.
    pasaje: str
    fuente: str
    documento: str


class ConsultarNormaResponse(BaseModel):
    encontrado: bool
    resultados: list[ResultadoNorma]
    latencia_ms: int
