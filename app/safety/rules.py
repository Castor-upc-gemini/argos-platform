"""Reglas no negociables de seguridad aplicadas después del modelo (plan.md §4).

Reglas críticas:
1. Fuerza semáforo ROJO cuando cualquiera de las tres banderas está activa:
   - involucra_gas                  -> forzado_por_regla = "gas"
   - involucra_tablero_general      -> forzado_por_regla = "tablero_general"
   - trabajo_en_altura_sin_proteccion -> forzado_por_regla = "altura"
2. Bajar la llave térmica de un circuito derivado (ej. para cambiar un tomacorriente)
   NO es intervenir el tablero general. Solo es tablero general cuando se interviene
   barras, acometida, medidor o el interruptor general del predio.
3. Si ninguna bandera está activa, forzado_por_regla queda en None aunque el modelo
   haya devuelto otro valor.
4. Incluye siempre el aviso legal oficial y limpia maestros_sugeridos si el nivel
   final no es rojo.
"""

import re

from app.schemas.diagnostico import (
    AVISO_LEGAL_OFICIAL,
    BanderasSeguridad,
    DiagnosticoResponse,
    ReglaForzada,
    SemaforoSeguridad,
)

MOTIVOS_FORZADOS: dict[ReglaForzada, str] = {
    "gas": (
        "Riesgo crítico por presencia o intervención en instalación de gas. "
        "No intervenga, ventile el área y llame a un maestro o técnico habilitado."
    ),
    "tablero_general": (
        "Riesgo eléctrico crítico por intervención en tablero general, barras o acometida. "
        "Requiere un profesional electricista certificado."
    ),
    "altura": (
        "Riesgo crítico por trabajo en altura sin protección contra caídas. "
        "No realice la tarea sin línea de vida, arnés y personal capacitado."
    ),
}

_PATRONES_INTERVENCION_TABLERO_GENERAL = (
    r"\bbarras\b",
    r"\bacometida\b",
    r"\binterruptor\s+general\b",
    r"\bllave\s+general\s+del\s+predio\b",
    r"\bmedidor\b",
    r"\bcablear\s+el\s+tablero\s+general\b",
    r"\bintervenir\s+(el\s+)?tablero\s+general\b",
    r"\bdesarmar\s+(el\s+)?tablero\s+general\b",
)

_PATRONES_SOLO_BAJAR_LLAVE_CIRCUITO = (
    r"\b(bajar|apagar|cortar|subir)\s+(la\s+)?llave\b",
    r"\bllave\s+(del\s+)?circuito\b",
    r"\bllave\s+t[eé]rmica\s+(del\s+)?(circuito|tomacorrientes?|alumbrado)\b",
    r"\btablero\s+de\s+pr[aá]ctica\b",
)


def es_intervencion_tablero_general(descripcion: str) -> bool:
    """Distingue intervenir el tablero general vs. solo bajar la llave de un circuito."""
    texto = (descripcion or "").strip().lower()
    if not texto:
        return False

    tiene_elemento_critico = any(
        re.search(patron, texto) for patron in _PATRONES_INTERVENCION_TABLERO_GENERAL
    )
    if tiene_elemento_critico:
        return True

    if any(re.search(patron, texto) for patron in _PATRONES_SOLO_BAJAR_LLAVE_CIRCUITO):
        return False

    return False


def determinar_regla_forzada(banderas: BanderasSeguridad) -> ReglaForzada | None:
    """Devuelve la regla prioritaria activa ('gas' > 'tablero_general' > 'altura') o None."""
    if banderas.involucra_gas:
        return "gas"
    if banderas.involucra_tablero_general:
        return "tablero_general"
    if banderas.trabajo_en_altura_sin_proteccion:
        return "altura"
    return None


def aplicar_reglas_semaforo(
    banderas: BanderasSeguridad,
    semaforo: SemaforoSeguridad,
) -> SemaforoSeguridad:
    """Aplica las reglas de seguridad inmutables sobre el semáforo."""
    regla = determinar_regla_forzada(banderas)
    if regla is not None:
        return SemaforoSeguridad(
            nivel="rojo",
            motivo=MOTIVOS_FORZADOS[regla],
            forzado_por_regla=regla,
        )

    return SemaforoSeguridad(
        nivel=semaforo.nivel,
        motivo=semaforo.motivo,
        forzado_por_regla=None,
    )


def aplicar_reglas_seguridad(
    diagnostico: DiagnosticoResponse,
    texto_contexto: str | None = None,
) -> DiagnosticoResponse:
    """Aplica todas las reglas de seguridad después del modelo sobre DiagnosticoResponse."""
    banderas = diagnostico.banderas.model_copy(deep=True)

    # Si el modelo marcó involucra_tablero_general por error cuando el contexto
    # solo describe bajar la llave de un circuito derivado (sin barras/acometida/general),
    # o viceversa si el texto menciona explícitamente barras/acometida.
    inspeccion_texto = " ".join(
        parte
        for parte in (
            diagnostico.problema.titulo,
            diagnostico.problema.descripcion,
            texto_contexto or "",
        )
        if parte
    )
    if es_intervencion_tablero_general(inspeccion_texto):
        banderas.involucra_tablero_general = True
    elif (
        banderas.involucra_tablero_general
        and not any(
            re.search(p, inspeccion_texto.lower())
            for p in _PATRONES_INTERVENCION_TABLERO_GENERAL
        )
        and any(
            re.search(p, inspeccion_texto.lower())
            for p in _PATRONES_SOLO_BAJAR_LLAVE_CIRCUITO
        )
    ):
        banderas.involucra_tablero_general = False

    semaforo_seguro = aplicar_reglas_semaforo(banderas, diagnostico.semaforo)
    maestros = list(diagnostico.maestros_sugeridos) if semaforo_seguro.nivel == "rojo" else []

    return diagnostico.model_copy(
        update={
            "banderas": banderas,
            "semaforo": semaforo_seguro,
            "maestros_sugeridos": maestros,
            "aviso_legal": AVISO_LEGAL_OFICIAL,
        }
    )
