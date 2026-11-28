"""Esquemas Pydantic del contrato de diagnóstico (plan.md §7 y §7.5)."""

from typing import Literal

from pydantic import BaseModel, Field

AVISO_LEGAL_OFICIAL = "Herramienta de apoyo. No reemplaza a un profesional certificado."

TipoMedia = Literal["foto", "video", "audio"]
PerfilUsuario = Literal["hogar", "maestro"]
CategoriaOficio = Literal["electricidad", "gasfiteria", "albanileria"]
NivelSemaforo = Literal["verde", "amarillo", "rojo"]
ReglaForzada = Literal["gas", "tablero_general", "altura"]


class ErrorDetalle(BaseModel):
    codigo: str
    mensaje: str


class ErrorResponse(BaseModel):
    error: ErrorDetalle


class ProblemaDiagnostico(BaseModel):
    titulo: str
    descripcion: str
    categoria: CategoriaOficio


class BanderasSeguridad(BaseModel):
    involucra_gas: bool
    involucra_tablero_general: bool
    trabajo_en_altura_sin_proteccion: bool


class SemaforoSeguridad(BaseModel):
    nivel: NivelSemaforo
    motivo: str
    forzado_por_regla: ReglaForzada | None = None


class NormaCitada(BaseModel):
    codigo: str
    titulo: str
    pasaje: str
    fuente: str


class MaterialPresupuesto(BaseModel):
    nombre: str
    cantidad: int | float = Field(gt=0)
    unidad: str
    precio_min: int | float = Field(ge=0)
    precio_max: int | float = Field(ge=0)
    fuente_url: str | None = None


class PresupuestoDiagnostico(BaseModel):
    min: int | float = Field(ge=0)
    max: int | float = Field(ge=0)
    moneda: Literal["PEN"] = "PEN"
    nota: str


class DesgloseRiesgo(BaseModel):
    categoria: str
    casos: int = Field(ge=0)


class RiesgoEstadistico(BaseModel):
    actividad: str
    periodo: str
    total_accidentes_mortales: int = Field(ge=0)
    desglose: list[DesgloseRiesgo] = Field(default_factory=list)
    fuente: str
    licencia: str


class MaestroSugerido(BaseModel):
    id: str
    nombre: str
    oficio: str
    distancia_km: float = Field(ge=0)
    telefono: str
    es_ficticio: Literal[True] = True


class DiagnosticoResponse(BaseModel):
    id: str
    problema: ProblemaDiagnostico
    banderas: BanderasSeguridad
    semaforo: SemaforoSeguridad
    epp: list[str]
    normas: list[NormaCitada]
    materiales: list[MaterialPresupuesto]
    presupuesto: PresupuestoDiagnostico
    riesgo_estadistico: RiesgoEstadistico | None = None
    maestros_sugeridos: list[MaestroSugerido] = Field(default_factory=list)
    aviso_legal: str = AVISO_LEGAL_OFICIAL
    latencia_ms: int = Field(ge=0)


class MaterialRequeridoAgente(BaseModel):
    """Material detectado por el agente raíz antes o durante la cotización."""

    nombre: str
    cantidad: int | float = Field(gt=0)
    unidad: str


class DiagnosticoAgenteOutput(BaseModel):
    """Esquema estructurado de salida del agente raíz ADK (T16)."""

    problema: ProblemaDiagnostico
    banderas: BanderasSeguridad
    semaforo: SemaforoSeguridad
    epp: list[str] = Field(default_factory=list)
    consulta_norma: str | None = None
    codigo_norma: str | None = None
    actividad_riesgo: str | None = None
    materiales_requeridos: list[MaterialRequeridoAgente] = Field(default_factory=list)
