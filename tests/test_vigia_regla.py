"""Regla en codigo del vigia (T09, plan seccion 7.4).

Es la regla que la demo necesita que no falle, asi que se prueba sola, sin
FastAPI, sin red y sin Gemini: entra una deteccion, sale un veredicto.
"""

from __future__ import annotations

import pytest

from app.safety.vigia import (
    ENFRIAMIENTO_S,
    UMBRAL_CONFIANZA,
    Deteccion,
    evaluar,
    reiniciar_enfriamiento,
)

PELIGRO = Deteccion("arriba", mano_cerca_cables=True, confianza=0.86)


@pytest.fixture(autouse=True)
def _limpio():
    reiniciar_enfriamiento()
    yield
    reiniciar_enfriamiento()


def test_llave_arriba_y_mano_cerca_dispara_alto():
    """El caso exacto de la demo."""
    v = evaluar(PELIGRO, "s1", ahora=0.0)
    assert v.alerta is True
    assert v.nivel == "ALTO"
    assert v.motivo == "Llave arriba y mano cerca de los cables"


def test_objeto_metalico_dispara_alto_aunque_la_llave_este_abajo():
    v = evaluar(Deteccion("abajo", objeto_metalico_cerca=True, confianza=0.9), "s1", ahora=0.0)
    assert v.alerta is True
    assert v.nivel == "ALTO"


def test_llave_abajo_y_mano_cerca_no_alerta():
    """Con el circuito cortado, la mano cerca de los cables es el trabajo normal."""
    v = evaluar(Deteccion("abajo", mano_cerca_cables=True, confianza=0.95), "s1", ahora=0.0)
    assert v.alerta is False
    assert v.nivel == "OK"


def test_llave_no_visible_no_alerta_por_si_sola():
    v = evaluar(Deteccion("no_visible", mano_cerca_cables=True, confianza=0.95), "s1", ahora=0.0)
    assert v.alerta is False


def test_sin_peligro_no_alerta():
    v = evaluar(Deteccion("abajo", confianza=0.99), "s1", ahora=0.0)
    assert v.alerta is False
    assert v.motivo == "Sin peligro detectado"


@pytest.mark.parametrize("confianza", [0.0, 0.3, 0.59])
def test_por_debajo_del_umbral_no_alerta(confianza):
    """Decision deliberada contra la fatiga de alarmas, no un descuido."""
    v = evaluar(Deteccion("arriba", mano_cerca_cables=True, confianza=confianza), "s1", ahora=0.0)
    assert v.alerta is False
    # Pero el motivo del peligro queda registrado, para poder afinar el umbral.
    assert v.motivos == ("Llave arriba y mano cerca de los cables",)


def test_justo_en_el_umbral_si_alerta():
    v = evaluar(
        Deteccion("arriba", mano_cerca_cables=True, confianza=UMBRAL_CONFIANZA), "s1", ahora=0.0
    )
    assert v.alerta is True


def test_enfriamiento_calla_la_alarma_repetida():
    """A 1 cuadro/s, sin enfriamiento sonaria cinco veces seguidas."""
    assert evaluar(PELIGRO, "s1", ahora=0.0).alerta is True
    assert evaluar(PELIGRO, "s1", ahora=1.0).alerta is False
    assert evaluar(PELIGRO, "s1", ahora=ENFRIAMIENTO_S - 0.1).alerta is False


def test_pasado_el_enfriamiento_vuelve_a_alertar():
    assert evaluar(PELIGRO, "s1", ahora=0.0).alerta is True
    assert evaluar(PELIGRO, "s1", ahora=ENFRIAMIENTO_S).alerta is True


def test_el_enfriamiento_es_por_sesion():
    """Dos maestros a la vez no se roban la alarma el uno al otro."""
    assert evaluar(PELIGRO, "s1", ahora=0.0).alerta is True
    assert evaluar(PELIGRO, "s2", ahora=0.1).alerta is True


def test_reiniciar_enfriamiento_deja_alertar_de_nuevo():
    assert evaluar(PELIGRO, "s1", ahora=0.0).alerta is True
    reiniciar_enfriamiento("s1")
    assert evaluar(PELIGRO, "s1", ahora=0.1).alerta is True
