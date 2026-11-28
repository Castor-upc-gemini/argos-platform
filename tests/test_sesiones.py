"""Sesiones del Modo en Vivo y las tools que las alimentan (T07, plan 7.2 y 7.3)."""

from __future__ import annotations

from app.agents.prompts.live import TOOLS


def _crear(cliente, tarea="cambiar tomacorriente"):
    r = cliente.post("/v1/sesiones", json={"perfil": "maestro", "tarea": tarea})
    assert r.status_code == 200
    return r.json()


def test_crear_sesion_devuelve_el_contrato_de_7_2(cliente):
    cuerpo = _crear(cliente)
    assert cuerpo["sesion_id"].startswith("ses_")
    config = cuerpo["config_live"]
    assert config["video_fps"] == 1
    assert config["idioma"] == "es-PE"
    assert config["modelo"]
    assert config["system_instruction"].startswith("Eres Argos")


def test_config_live_declara_las_cuatro_tools_de_la_tabla_7_3(cliente):
    config = _crear(cliente)["config_live"]
    nombres = [t["name"] for t in config["tools"]]
    assert nombres == [
        "consultar_norma",
        "consultar_riesgo_estadistico",
        "registrar_paso",
        "lanzar_alerta",
    ]


def test_cada_tool_declara_parametros_validos():
    """Si una declaracion esta mal formada, el Live la rechaza entera."""
    for tool in TOOLS:
        assert tool["parameters"]["type"] == "object"
        assert tool["parameters"]["properties"]
        for obligatorio in tool["parameters"]["required"]:
            assert obligatorio in tool["parameters"]["properties"]


def test_cada_sesion_tiene_un_id_distinto(cliente):
    assert _crear(cliente)["sesion_id"] != _crear(cliente)["sesion_id"]


def test_cerrar_arma_el_resumen_con_pasos_normas_y_alertas(cliente):
    sid = _crear(cliente)["sesion_id"]
    cliente.post(
        "/v1/tools/registrar_paso",
        json={
            "sesion_id": sid,
            "numero": 1,
            "descripcion": "Bajo la llave del circuito",
            "norma_codigo": "RNE EM.010",
        },
    )
    cliente.post(
        "/v1/tools/registrar_paso",
        json={"sesion_id": sid, "numero": 2, "descripcion": "Verifico ausencia de tension"},
    )
    cliente.post(
        "/v1/tools/lanzar_alerta",
        json={"sesion_id": sid, "motivo": "Mano cerca de bornes", "origen": "modelo"},
    )

    cuerpo = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()
    assert cuerpo["sesion_id"] == sid
    assert [p["numero"] for p in cuerpo["pasos"]] == [1, 2]
    assert cuerpo["normas"] == ["RNE EM.010"]
    assert len(cuerpo["alertas"]) == 1
    assert cuerpo["alertas"][0]["origen"] == "modelo"
    assert "cambiar tomacorriente" in cuerpo["resumen"]
    assert cuerpo["duracion_s"] >= 0


def test_cerrar_una_sesion_sin_pasos_no_revienta(cliente):
    sid = _crear(cliente)["sesion_id"]
    cuerpo = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()
    assert cuerpo["pasos"] == []
    assert cuerpo["normas"] == []
    assert "sin pasos" in cuerpo["resumen"].lower()


def test_cerrar_dos_veces_no_cambia_la_duracion(cliente):
    """La app puede reintentar el cierre si se le cae la red."""
    sid = _crear(cliente)["sesion_id"]
    primero = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()
    segundo = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()
    assert primero["duracion_s"] == segundo["duracion_s"]
    assert primero["resumen"] == segundo["resumen"]


def test_repetir_el_numero_de_paso_corrige_en_vez_de_duplicar(cliente):
    sid = _crear(cliente)["sesion_id"]
    cliente.post(
        "/v1/tools/registrar_paso",
        json={"sesion_id": sid, "numero": 1, "descripcion": "Primera version"},
    )
    cliente.post(
        "/v1/tools/registrar_paso",
        json={"sesion_id": sid, "numero": 1, "descripcion": "Version corregida"},
    )
    pasos = cliente.post(f"/v1/sesiones/{sid}/cerrar").json()["pasos"]
    assert len(pasos) == 1
    assert pasos[0]["descripcion"] == "Version corregida"


def test_las_normas_del_resumen_no_se_repiten(cliente):
    sid = _crear(cliente)["sesion_id"]
    for n in (1, 2, 3):
        cliente.post(
            "/v1/tools/registrar_paso",
            json={
                "sesion_id": sid,
                "numero": n,
                "descripcion": f"Paso {n}",
                "norma_codigo": "RNE EM.010",
            },
        )
    assert cliente.post(f"/v1/sesiones/{sid}/cerrar").json()["normas"] == ["RNE EM.010"]


def test_registrar_paso_en_sesion_inexistente_da_404(cliente):
    r = cliente.post(
        "/v1/tools/registrar_paso",
        json={"sesion_id": "ses_NOEXISTE", "numero": 1, "descripcion": "x"},
    )
    assert r.status_code == 404
    assert r.json()["detail"]["error"]["codigo"] == "SESION_NO_ENCONTRADA"


def test_lanzar_alerta_en_sesion_inexistente_da_404(cliente):
    r = cliente.post(
        "/v1/tools/lanzar_alerta", json={"sesion_id": "ses_NOEXISTE", "motivo": "x"}
    )
    assert r.status_code == 404


def test_cerrar_sesion_inexistente_da_404(cliente):
    assert cliente.post("/v1/sesiones/ses_NOEXISTE/cerrar").status_code == 404
