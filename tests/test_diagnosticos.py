"""Tests de contrato para POST /v1/diagnosticos, fixtures y límites (T15, T20, T22, T23, T25)."""

import json
from pathlib import Path
import struct

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.schemas.diagnostico import AVISO_LEGAL_OFICIAL, DiagnosticoResponse
from eval.diagnostico_demo.probar_demo import (
    CASOS_REALES,
    ejecutar_smoke_demo,
    generar_fotos_demo,
    mime_de_foto,
    rutas_fotos_reales,
)

API_KEY = "test-argos-secret-key"
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

MINIMAL_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
MINIMAL_M4A = b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00M4A mp42isom"


def _build_mp4_bytes(duration_seconds: float, timescale: int = 1000) -> bytes:
    ftyp = struct.pack(">I4s4sI4s", 20, b"ftyp", b"isom", 0, b"isom")
    duration_units = int(round(duration_seconds * timescale))
    mvhd_payload = (
        struct.pack(">B3sIIII", 0, b"\x00\x00\x00", 0, 0, timescale, duration_units)
        + b"\x00" * 80
    )
    mvhd = struct.pack(">I4s", 8 + len(mvhd_payload), b"mvhd") + mvhd_payload
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    return ftyp + moov


@pytest.fixture(autouse=True)
def _env_setup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ARGOS_API_KEY", API_KEY)
    monkeypatch.setenv("ARGOS_MOCK", "1")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test_argos.db"))


def test_fixtures_cumplen_esquema_seccion_7_5() -> None:
    amarillo = DiagnosticoResponse.model_validate(
        json.loads((FIXTURES_DIR / "diagnostico_amarillo.json").read_text(encoding="utf-8"))
    )
    rojo = DiagnosticoResponse.model_validate(
        json.loads((FIXTURES_DIR / "diagnostico_rojo.json").read_text(encoding="utf-8"))
    )

    assert amarillo.semaforo.nivel == "amarillo"
    assert amarillo.semaforo.forzado_por_regla is None
    assert amarillo.maestros_sugeridos == []
    assert amarillo.aviso_legal == AVISO_LEGAL_OFICIAL

    assert rojo.semaforo.nivel == "rojo"
    assert rojo.banderas.involucra_gas is True
    assert rojo.semaforo.forzado_por_regla == "gas"
    assert len(rojo.maestros_sugeridos) >= 1
    assert all(m.es_ficticio is True for m in rojo.maestros_sugeridos)


def test_exige_x_argos_key_y_respeta_formato_error() -> None:
    with TestClient(app) as client:
        sin_key = client.post("/v1/diagnosticos")
        key_mala = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": "incorrecta"},
            files={"media": ("foto.jpg", MINIMAL_JPEG, "image/jpeg")},
            data={"tipo_media": "foto", "perfil": "hogar"},
        )

    assert sin_key.status_code == 401
    assert set(sin_key.json().keys()) == {"error"}
    assert sin_key.json()["error"]["codigo"] == "NO_AUTORIZADO"

    assert key_mala.status_code == 401
    assert key_mala.json()["error"]["codigo"] == "NO_AUTORIZADO"


def test_limites_20mb_video_30s_y_audio_m4a() -> None:
    exceso = b"\x00" * (20 * 1024 * 1024 + 1)
    video_ok = _build_mp4_bytes(24.0)
    video_largo = _build_mp4_bytes(31.5)

    with TestClient(app) as client:
        r_grande = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": ("grande.jpg", exceso, "image/jpeg")},
            data={"tipo_media": "foto", "perfil": "hogar"},
        )
        r_vid_ok = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": ("corto.mp4", video_ok, "video/mp4")},
            data={"tipo_media": "video", "perfil": "maestro"},
        )
        r_vid_largo = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": ("largo.mp4", video_largo, "video/mp4")},
            data={"tipo_media": "video", "perfil": "maestro"},
        )
        r_audio = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": ("voz.m4a", MINIMAL_M4A, "audio/m4a")},
            data={"tipo_media": "audio", "perfil": "hogar"},
        )

    assert r_grande.status_code == 413
    assert r_grande.json()["error"]["codigo"] == "MEDIA_INVALIDA"

    assert r_vid_ok.status_code == 200
    assert r_vid_largo.status_code == 400
    assert r_vid_largo.json() == {
        "error": {"codigo": "MEDIA_INVALIDA", "mensaje": "El video supera 30 segundos."}
    }
    assert r_audio.status_code == 200


def test_tres_fotos_demo_de_punta_a_punta_mock() -> None:
    fotos = generar_fotos_demo()
    assert len(fotos) == 3
    for f in fotos:
        assert f.exists() and f.stat().st_size > 100

    with TestClient(app) as client:
        r1 = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": (fotos[0].name, fotos[0].read_bytes(), "image/png")},
            data={
                "tipo_media": "foto",
                "perfil": "hogar",
                "categoria": "electricidad",
                "descripcion": "Tomacorriente sin línea a tierra",
            },
        )
        r2 = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": (fotos[1].name, fotos[1].read_bytes(), "image/png")},
            data={
                "tipo_media": "foto",
                "perfil": "maestro",
                "categoria": "electricidad",
                "descripcion": "Tablero de práctica: bajar la llave del circuito",
            },
        )
        r3 = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": (fotos[2].name, fotos[2].read_bytes(), "image/png")},
            data={
                "tipo_media": "foto",
                "perfil": "hogar",
                "categoria": "gasfiteria",
                "descripcion": "Fuga en válvula de gas",
            },
        )

    d1 = DiagnosticoResponse.model_validate(r1.json())
    d2 = DiagnosticoResponse.model_validate(r2.json())
    d3 = DiagnosticoResponse.model_validate(r3.json())

    assert d1.semaforo.nivel == "amarillo"
    assert d1.maestros_sugeridos == []

    assert d2.banderas.involucra_tablero_general is False
    assert d2.semaforo.nivel == "amarillo"
    assert d2.maestros_sugeridos == []

    assert d3.semaforo.nivel == "rojo"
    assert d3.semaforo.forzado_por_regla == "gas"
    assert len(d3.maestros_sugeridos) >= 1
    assert all(m.es_ficticio is True for m in d3.maestros_sugeridos)


def test_tres_fotos_reales_de_demo_existen_y_tienen_mime_jpeg() -> None:
    """T23: las 3 fotos reales están descargadas y se envían como image/jpeg."""
    rutas = rutas_fotos_reales()
    assert [r.name for r in rutas] == [nombre for nombre, _, _, _ in CASOS_REALES]
    for ruta in rutas:
        assert ruta.stat().st_size > 1024
        assert mime_de_foto(ruta) == "image/jpeg"


def test_tres_fotos_reales_de_punta_a_punta(monkeypatch: pytest.MonkeyPatch) -> None:
    """T23: el smoke oficial corre con las fotos reales y respeta el contrato §7.5.

    Determinista: fuerza ARGOS_MOCK=1 para no depender de la cuota de Gemini. La corrida
    contra el modelo real se hace a mano con `python -m eval.diagnostico_demo.probar_demo`.
    """
    monkeypatch.setenv("ARGOS_MOCK", "1")

    resultados = ejecutar_smoke_demo(usar_reales=True)

    assert len(resultados) == 3
    assert [r["archivo"] for r in resultados] == [n for n, _, _, _ in CASOS_REALES]
    for r in resultados:
        assert r["status_code"] == 200, r
        assert r["error"] is None
        assert r["nivel"] in {"verde", "amarillo", "rojo"}
        assert r["presupuesto"]["moneda"] == "PEN"
        assert r["latencia_ms"] >= 0

    # real_03.jpg es el balón de GLP: la regla de gas tiene que forzar rojo y sugerir maestros.
    caso_gas = resultados[2]
    assert caso_gas["nivel"] == "rojo"
    assert caso_gas["forzado_por_regla"] == "gas"
    assert caso_gas["maestros_sugeridos"] >= 1
