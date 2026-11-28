"""Tests unitarios exhaustivos para app/safety/rules.py (T19 — plan.md §4 y §7.5)."""

from app.safety.rules import aplicar_reglas_seguridad, es_intervencion_tablero_general
from app.schemas.diagnostico import (
    AVISO_LEGAL_OFICIAL,
    BanderasSeguridad,
    DiagnosticoResponse,
    MaestroSugerido,
    PresupuestoDiagnostico,
    ProblemaDiagnostico,
    SemaforoSeguridad,
)


def _crear_respuesta_base(
    *,
    nivel: str = "verde",
    motivo: str = "Trabajo sencillo.",
    forzado_por_regla: str | None = None,
    gas: bool = False,
    tablero: bool = False,
    altura: bool = False,
    titulo: str = "Cambio de tomacorriente",
    descripcion: str = "Reemplazo simple en pared.",
    maestros: list[MaestroSugerido] | None = None,
) -> DiagnosticoResponse:
    return DiagnosticoResponse(
        id="dia_test_rules_01",
        problema=ProblemaDiagnostico(
            titulo=titulo,
            descripcion=descripcion,
            categoria="electricidad",
        ),
        banderas=BanderasSeguridad(
            involucra_gas=gas,
            involucra_tablero_general=tablero,
            trabajo_en_altura_sin_proteccion=altura,
        ),
        semaforo=SemaforoSeguridad(
            nivel=nivel,  # type: ignore[arg-type]
            motivo=motivo,
            forzado_por_regla=forzado_por_regla,  # type: ignore[arg-type]
        ),
        epp=["Guantes dieléctricos"],
        normas=[],
        materiales=[],
        presupuesto=PresupuestoDiagnostico(min=0, max=0, moneda="PEN", nota="Precio de ejemplo"),
        riesgo_estadistico=None,
        maestros_sugeridos=maestros or [],
        aviso_legal="texto alterado por el modelo",
        latencia_ms=100,
    )


def test_bandera_gas_fuerza_rojo_aunque_modelo_diga_verde() -> None:
    base = _crear_respuesta_base(nivel="verde", gas=True)
    res = aplicar_reglas_seguridad(base)

    assert res.semaforo.nivel == "rojo"
    assert res.semaforo.forzado_por_regla == "gas"
    assert "gas" in res.semaforo.motivo.lower()
    assert res.aviso_legal == AVISO_LEGAL_OFICIAL


def test_bandera_tablero_general_fuerza_rojo() -> None:
    base = _crear_respuesta_base(
        nivel="amarillo",
        tablero=True,
        titulo="Cambio de interruptor general",
        descripcion="Se requiere intervenir las barras del tablero general.",
    )
    res = aplicar_reglas_seguridad(base)

    assert res.semaforo.nivel == "rojo"
    assert res.semaforo.forzado_por_regla == "tablero_general"
    assert "tablero general" in res.semaforo.motivo.lower()


def test_bandera_altura_sin_proteccion_fuerza_rojo() -> None:
    base = _crear_respuesta_base(nivel="verde", altura=True)
    res = aplicar_reglas_seguridad(base)

    assert res.semaforo.nivel == "rojo"
    assert res.semaforo.forzado_por_regla == "altura"
    assert "altura" in res.semaforo.motivo.lower()


def test_prioridad_cuando_varias_banderas_estan_activas() -> None:
    gas_y_altura = aplicar_reglas_seguridad(
        _crear_respuesta_base(nivel="verde", gas=True, tablero=True, altura=True)
    )
    assert gas_y_altura.semaforo.nivel == "rojo"
    assert gas_y_altura.semaforo.forzado_por_regla == "gas"

    tablero_y_altura = aplicar_reglas_seguridad(
        _crear_respuesta_base(
            nivel="amarillo",
            gas=False,
            tablero=True,
            altura=True,
            descripcion="Cablear el tablero general sobre escalera.",
        )
    )
    assert tablero_y_altura.semaforo.nivel == "rojo"
    assert tablero_y_altura.semaforo.forzado_por_regla == "tablero_general"


def test_sin_banderas_limpia_forzado_por_regla_y_maestros_si_no_es_rojo() -> None:
    maestro_demo = MaestroSugerido(
        id="mae_1",
        nombre="Demo",
        oficio="Electricista",
        distancia_km=1.0,
        telefono="+51 900 000 000",
        es_ficticio=True,
    )
    base = _crear_respuesta_base(
        nivel="amarillo",
        motivo="Usar guantes dieléctricos.",
        forzado_por_regla="gas",
        maestros=[maestro_demo],
    )
    res = aplicar_reglas_seguridad(base)

    assert res.semaforo.nivel == "amarillo"
    assert res.semaforo.forzado_por_regla is None
    assert res.semaforo.motivo == "Usar guantes dieléctricos."
    assert res.maestros_sugeridos == []


def test_distingue_bajar_llave_de_circuito_vs_tablero_general() -> None:
    assert (
        es_intervencion_tablero_general(
            "Bajar la llave térmica del circuito de tomacorrientes en el tablero de práctica"
        )
        is False
    )
    assert (
        es_intervencion_tablero_general(
            "Intervenir las barras colectoras y la acometida del tablero general"
        )
        is True
    )

    # Si el modelo marcó involucra_tablero_general erróneamente cuando solo se baja la llave del circuito:
    falso_positivo = _crear_respuesta_base(
        nivel="amarillo",
        tablero=True,
        titulo="Cambiar tomacorriente",
        descripcion="Bajar la llave del circuito antes de retirar la tapa.",
    )
    corregido = aplicar_reglas_seguridad(falso_positivo)
    assert corregido.banderas.involucra_tablero_general is False
    assert corregido.semaforo.nivel == "amarillo"
    assert corregido.semaforo.forzado_por_regla is None
