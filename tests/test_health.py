from fastapi.testclient import TestClient
import pytest

from app.main import app


def test_health_responde_con_el_contrato_de_la_seccion_7_1():
    with TestClient(app) as client:
        response = client.get("/v1/health")

    assert response.status_code == 200
    cuerpo = response.json()
    assert cuerpo["ok"] is True
    assert "mock" in cuerpo
    assert set(cuerpo["modelos"]) == {"flash", "live"}


def test_health_en_la_raiz_responde_200():
    """Sonda de vida del tunel de ngrok (scripts/exponer.sh)."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_v1_health_devuelve_ok_y_los_modelos_en_uso(monkeypatch: pytest.MonkeyPatch) -> None:
    """T53: GET /v1/health responde ok con los modelos en uso y sin exigir X-Argos-Key."""
    monkeypatch.setenv("GEMINI_FLASH_MODEL", "gemini-3-flash-preview")
    monkeypatch.setenv("GEMINI_LIVE_MODEL", "gemini-live-demo")
    monkeypatch.setenv("ARGOS_MOCK", "0")

    with TestClient(app) as client:
        response = client.get("/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["mock"] is False
    # La app consume exactamente esta forma en checkHealth() (lib/core/api/api_client.dart).
    assert body["modelos"] == {
        "flash": "gemini-3-flash-preview",
        "live": "gemini-live-demo",
    }


def test_v1_health_refleja_el_modo_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARGOS_MOCK", "1")

    with TestClient(app) as client:
        response = client.get("/v1/health")

    assert response.status_code == 200
    assert response.json()["mock"] is True
