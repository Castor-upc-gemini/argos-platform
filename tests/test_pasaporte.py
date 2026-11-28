"""Pasaporte del Maestro sobre las sesiones guardadas (T36, plan 7.6)."""

from __future__ import annotations

import sqlite3

from app.data.db import init_db
from app.data.pasaporte import ETIQUETA, MAESTRO_DEMO_ID


def _trabajo(cliente, tarea, normas=(), alertas=0, cerrar=True, **extra):
    sid = cliente.post(
        "/v1/sesiones", json={"perfil": "maestro", "tarea": tarea, **extra}
    ).json()["sesion_id"]
    for n, norma in enumerate(normas, start=1):
        cliente.post(
            "/v1/tools/registrar_paso",
            json={"sesion_id": sid, "numero": n, "descripcion": f"Paso {n}", "norma_codigo": norma},
        )
    for _ in range(alertas):
        cliente.post("/v1/tools/lanzar_alerta", json={"sesion_id": sid, "motivo": "Mano cerca"})
    if cerrar:
        cliente.post(f"/v1/sesiones/{sid}/cerrar")
    return sid


def test_pasaporte_devuelve_el_contrato_que_lee_la_app(cliente):
    sid = _trabajo(
        cliente,
        "cambio de tomacorriente con puesta a tierra",
        normas=["RNE EM.010", "RNE EM.010"],
        alertas=1,
    )
    r = cliente.get(f"/v1/pasaporte/{MAESTRO_DEMO_ID}")
    assert r.status_code == 200
    cuerpo = r.json()

    assert cuerpo["maestro"]["id"] == MAESTRO_DEMO_ID
    assert cuerpo["maestro"]["nombre"]
    assert cuerpo["maestro"]["oficio"]
    assert cuerpo["maestro"]["es_ficticio"] is True
    assert len(cuerpo["trabajos"]) == 1
    trabajo = cuerpo["trabajos"][0]
    assert trabajo == {
        "sesion_id": sid,
        "titulo": "Cambio de tomacorriente con puesta a tierra",
        "fecha": trabajo["fecha"],
        "normas": ["RNE EM.010"],
        "alertas_atendidas": 1,
        "miniatura_url": None,
    }
    assert trabajo["fecha"].endswith("-05:00")


def test_la_etiqueta_dice_que_no_es_evidencia_oficial(cliente):
    cuerpo = cliente.get(f"/v1/pasaporte/{MAESTRO_DEMO_ID}").json()
    assert cuerpo["etiqueta"] == ETIQUETA
    assert "certificación MTPE" in cuerpo["etiqueta"]
    assert "No es evidencia oficial" in cuerpo["aviso"]


def test_solo_cuentan_las_sesiones_cerradas_y_la_mas_reciente_va_primero(cliente):
    primera = _trabajo(cliente, "primer trabajo")
    _trabajo(cliente, "trabajo en curso", cerrar=False)
    segunda = _trabajo(cliente, "segundo trabajo")
    ids = [t["sesion_id"] for t in cliente.get(f"/v1/pasaporte/{MAESTRO_DEMO_ID}").json()["trabajos"]]
    assert ids == [segunda, primera]


def test_el_alias_mae_demo_de_la_app_apunta_al_maestro_demo(cliente):
    _trabajo(cliente, "instalar luminaria")
    cuerpo = cliente.get("/v1/pasaporte/mae_demo").json()
    assert cuerpo["maestro"]["id"] == MAESTRO_DEMO_ID
    assert len(cuerpo["trabajos"]) == 1


def test_cada_maestro_ve_solo_sus_trabajos(cliente):
    _trabajo(cliente, "cambiar valvula", maestro_id="mae_demo_gas_01")
    _trabajo(cliente, "cambiar tomacorriente")
    gas = cliente.get("/v1/pasaporte/mae_demo_gas_01").json()["trabajos"]
    assert [t["titulo"] for t in gas] == ["Cambiar valvula"]


def test_las_sesiones_del_perfil_hogar_no_entran_al_pasaporte(cliente):
    sid = cliente.post("/v1/sesiones", json={"perfil": "hogar", "tarea": "foco"}).json()["sesion_id"]
    cliente.post(f"/v1/sesiones/{sid}/cerrar")
    assert cliente.get(f"/v1/pasaporte/{MAESTRO_DEMO_ID}").json()["trabajos"] == []


def test_maestro_inexistente_da_404(cliente):
    r = cliente.get("/v1/pasaporte/mae_NOEXISTE")
    assert r.status_code == 404
    assert r.json()["detail"]["error"]["codigo"] == "MAESTRO_NO_ENCONTRADO"


def test_init_db_agrega_maestro_id_a_una_base_vieja(tmp_path):
    """Un argos.db creado antes de T36 no tiene la columna y no debe romperse."""
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as con:
        con.execute(
            "CREATE TABLE sesiones (id TEXT PRIMARY KEY, perfil TEXT NOT NULL,"
            " fuente_camara TEXT, tarea TEXT, creada_en TEXT NOT NULL,"
            " cerrada_en TEXT, resumen TEXT)"
        )
    init_db(str(ruta))
    init_db(str(ruta))  # idempotente
    with sqlite3.connect(ruta) as con:
        columnas = {f[1] for f in con.execute("PRAGMA table_info(sesiones)")}
    assert "maestro_id" in columnas
