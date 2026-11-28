"""Endpoint del vigia y su modo mock (T08 y T13, plan seccion 7.4).

Gemini no se llama de verdad en ningun test: o se usa el modo mock (T13) o se
sustituye `detectar`. Asi la suite corre en segundos, sin red ni cuota, y lo que
se prueba es nuestro codigo y no el de Google.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from app.config import settings
from app.routers import vigia as router_vigia
from app.safety.vigia import Deteccion

JPEG_FALSO = base64.b64encode(b"\xff\xd8\xff\xe0 no es un jpeg real").decode()


def _crear_sesion(cliente):
    return cliente.post("/v1/sesiones", json={"perfil": "maestro"}).json()["sesion_id"]


def _frame(cliente, sid, **extra):
    return cliente.post(
        "/v1/vigia/frame", json={"sesion_id": sid, "frame_jpeg_base64": JPEG_FALSO, **extra}
    )


@pytest.fixture
def con_deteccion(monkeypatch):
    """Sustituye la llamada a Gemini por una deteccion fija."""

    def _aplicar(deteccion: Deteccion):
        monkeypatch.setattr(settings, "argos_mock", False)
        monkeypatch.setattr(router_vigia, "detectar", lambda _: deteccion)

    return _aplicar


def test_frame_peligroso_devuelve_alto_con_el_contrato_de_7_4(cliente, con_deteccion):
    con_deteccion(Deteccion("arriba", mano_cerca_cables=True, confianza=0.86))
    sid = _crear_sesion(cliente)

    cuerpo = _frame(cliente, sid).json()
    assert cuerpo["alerta"] is True
    assert cuerpo["nivel"] == "ALTO"
    assert cuerpo["motivo"] == "Llave arriba y mano cerca de los cables"
    assert cuerpo["deteccion"] == {
        "llave_estado": "arriba",
        "mano_cerca_cables": True,
        "objeto_metalico_cerca": False,
        "confianza": 0.86,
    }
    assert isinstance(cuerpo["latencia_ms"], int)


def test_frame_seguro_no_alerta(cliente, con_deteccion):
    con_deteccion(Deteccion("abajo", confianza=0.9))
    sid = _crear_sesion(cliente)
    cuerpo = _frame(cliente, sid).json()
    assert cuerpo["alerta"] is False
    assert cuerpo["nivel"] == "OK"


def test_el_enfriamiento_tambien_aplica_por_http(cliente, con_deteccion):
    """La app manda 1 cuadro/s: el segundo no puede volver a gritar."""
    con_deteccion(Deteccion("arriba", mano_cerca_cables=True, confianza=0.9))
    sid = _crear_sesion(cliente)
    assert _frame(cliente, sid).json()["alerta"] is True
    assert _frame(cliente, sid).json()["alerta"] is False


def test_la_alerta_del_vigia_queda_en_el_resumen_de_la_sesion(cliente, con_deteccion):
    con_deteccion(Deteccion("arriba", mano_cerca_cables=True, confianza=0.9))
    sid = _crear_sesion(cliente)
    _frame(cliente, sid)

    alertas = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()["alertas"]
    assert len(alertas) == 1
    assert alertas[0]["origen"] == "vigia"


def test_una_sesion_desconocida_no_impide_avisar(cliente, con_deteccion):
    """Avisar al maestro importa mas que registrar: el 404 aqui seria peor."""
    con_deteccion(Deteccion("arriba", mano_cerca_cables=True, confianza=0.9))
    r = _frame(cliente, "ses_NOEXISTE")
    assert r.status_code == 200
    assert r.json()["alerta"] is True


def test_base64_invalido_da_422(cliente, monkeypatch):
    monkeypatch.setattr(settings, "argos_mock", False)
    sid = _crear_sesion(cliente)
    r = cliente.post(
        "/v1/vigia/frame", json={"sesion_id": sid, "frame_jpeg_base64": "no es base64 !!!"}
    )
    assert r.status_code == 422
    assert r.json()["detail"]["error"]["codigo"] == "FRAME_INVALIDO"


# --- T13: modo mock ---------------------------------------------------------


def test_modo_mock_responde_sin_llamar_a_gemini(cliente, monkeypatch):
    monkeypatch.setattr(settings, "argos_mock", True)

    def _explota(_):
        raise AssertionError("en modo mock no se debe llamar a Gemini")

    monkeypatch.setattr(router_vigia, "detectar", _explota)

    cuerpo = _frame(cliente, _crear_sesion(cliente)).json()
    assert cuerpo["alerta"] is True
    assert cuerpo["nivel"] == "ALTO"


def test_la_fixture_del_mock_existe_y_cuadra_con_la_regla():
    """Si alguien edita la fixture y la deja inofensiva, el ensayo no alertaria."""
    datos = json.loads(Path("fixtures/vigia_alto.json").read_text(encoding="utf-8"))
    assert datos["alerta"] is True
    assert datos["nivel"] == "ALTO"
    d = datos["deteccion"]
    assert d["llave_estado"] == "arriba"
    assert d["mano_cerca_cables"] is True
    assert d["confianza"] >= 0.6
