from fastapi.testclient import TestClient

from app.main import app


def test_health_responde_con_el_contrato_de_la_seccion_7_1():
    with TestClient(app) as client:
        response = client.get("/v1/health")

    assert response.status_code == 200
    cuerpo = response.json()
    assert cuerpo["ok"] is True
    assert "mock" in cuerpo
    assert set(cuerpo["modelos"]) == {"flash", "live"}
