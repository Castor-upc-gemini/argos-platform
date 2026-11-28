"""Regla en codigo del vigia de peligro (T09, plan seccion 7.4). NO NEGOCIABLE.

Quien decide el ALTO es este archivo, no el modelo. Gemini Flash solo mira el
cuadro y rellena un JSON con lo que ve; la decision de alarmar se toma aqui, con
un if. Asi la alerta no depende de que el modelo Live decida hablar, que es
justo lo que no queremos que falle delante del jurado.

    ALTO si (llave_estado == "arriba" y mano_cerca_cables) o objeto_metalico_cerca
    Solo si confianza >= 0.6   [SUPUESTO] el umbral se ajusta con el set de evaluacion
    Enfriamiento de 5 s por sesion, para no repetir la alarma

Sobre el umbral: por debajo de 0.6 NO se alarma. Es una decision deliberada
contra la fatiga de alarmas, no un descuido. Si el vigia grita en cada cuadro
dudoso, el maestro aprende a ignorarlo y la funcion deja de servir. El precio es
que una deteccion dudosa pasa en silencio, y por eso el vigia es una segunda
red: la primera es el modelo Live, que ve el mismo cuadro.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

UMBRAL_CONFIANZA = 0.6
ENFRIAMIENTO_S = 5.0

# Ultimo instante en que cada sesion disparo una alerta (reloj monotono).
_ultima_alerta: dict[str, float] = {}


@dataclass(frozen=True)
class Deteccion:
    """Lo que Gemini Flash dice que ve en el cuadro. Sin juicio, solo observacion."""

    llave_estado: str = "no_visible"  # "arriba" | "abajo" | "no_visible"
    mano_cerca_cables: bool = False
    objeto_metalico_cerca: bool = False
    confianza: float = 0.0


@dataclass(frozen=True)
class Veredicto:
    alerta: bool
    nivel: str  # "ALTO" | "OK"
    motivo: str
    motivos: tuple[str, ...] = field(default=())


def _motivos_de(d: Deteccion) -> tuple[str, ...]:
    """Que condiciones de peligro se cumplen, sin mirar confianza ni enfriamiento."""
    motivos: list[str] = []
    if d.llave_estado == "arriba" and d.mano_cerca_cables:
        motivos.append("Llave arriba y mano cerca de los cables")
    if d.objeto_metalico_cerca:
        motivos.append("Objeto metalico cerca de los cables")
    return tuple(motivos)


def evaluar(
    deteccion: Deteccion,
    sesion_id: str,
    ahora: float | None = None,
) -> Veredicto:
    """Decide si este cuadro merece un ALTO.

    `ahora` se puede inyectar para que los tests controlen el enfriamiento sin
    dormir el proceso.
    """
    ahora = time.monotonic() if ahora is None else ahora
    motivos = _motivos_de(deteccion)

    if not motivos:
        return Veredicto(False, "OK", "Sin peligro detectado")

    if deteccion.confianza < UMBRAL_CONFIANZA:
        return Veredicto(
            False,
            "OK",
            f"Deteccion por debajo del umbral de confianza ({deteccion.confianza:.2f})",
            motivos,
        )

    previa = _ultima_alerta.get(sesion_id)
    if previa is not None and (ahora - previa) < ENFRIAMIENTO_S:
        return Veredicto(False, "OK", "En enfriamiento, ya se alerto hace menos de 5 s", motivos)

    _ultima_alerta[sesion_id] = ahora
    return Veredicto(True, "ALTO", " y ".join(motivos), motivos)


def reiniciar_enfriamiento(sesion_id: str | None = None) -> None:
    """Olvida el enfriamiento de una sesion, o de todas. Lo usan los tests y el cierre."""
    if sesion_id is None:
        _ultima_alerta.clear()
    else:
        _ultima_alerta.pop(sesion_id, None)
