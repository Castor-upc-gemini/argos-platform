"""Tool riesgo_estadistico sobre el CSV del MTPE (plan seccion 7.3).

Los tests que necesitan el CSV se saltan si no esta en disco: el archivo no se
versiona (ver data/README.md) y nadie deberia quedarse con la suite roja por eso.
"""

from pathlib import Path

import pytest

from app.config import settings
from app.data.mtpe import (
    DatosNoDisponibles,
    normalizar,
    riesgo_estadistico,
    terminos_de,
)

hay_csv = Path(settings.mtpe_accidentes_csv).is_file()
necesita_csv = pytest.mark.skipif(not hay_csv, reason="falta el CSV del MTPE en data/mtpe/")


# --- Lo que no toca el archivo ---

def test_normalizar_quita_acentos_y_sube_a_mayusculas():
    assert normalizar("Construcción") == "CONSTRUCCION"
    assert normalizar("eléctrica") == "ELECTRICA"


@pytest.mark.parametrize(
    "actividad, esperado",
    [
        ("trabajo electrico en vivienda", "ELECTRIC"),
        ("cambiar un tomacorriente", "ELECTRIC"),
        ("bajar la llave del tablero", "ELECTRIC"),
        ("trabajo en altura", "ALTURA"),
        ("instalacion de gas", "GAS"),
    ],
)
def test_terminos_reconoce_los_oficios_de_la_demo(actividad, esperado):
    assert esperado in terminos_de(actividad)


def test_terminos_no_inventa_para_algo_no_mapeado():
    assert terminos_de("pintar una pared") == []


# --- Contrato de la seccion 7.3 ---

@necesita_csv
def test_respuesta_trae_todos_los_campos_del_contrato():
    r = riesgo_estadistico("trabajo electrico")
    assert set(r) >= {
        "actividad",
        "periodo",
        "total_accidentes_mortales",
        "desglose",
        "fuente",
        "licencia",
    }
    assert r["licencia"] == "ODC-By 1.0"
    assert "MTPE" in r["fuente"]


@necesita_csv
def test_periodo_sale_del_archivo_no_de_un_supuesto():
    assert riesgo_estadistico("trabajo electrico")["periodo"] == "2012 a 2024"


@necesita_csv
def test_electricidad_encuentra_las_dos_categorias_del_dataset():
    """El dataset etiqueta lo mismo de dos formas, una con acento.

    'CONTACTO CON ELECTRICIDAD' y 'CONTACTO CON LA CORRIENTE ELECTRICA' son la
    misma cosa; si la busqueda no ignora acentos se pierden 16 casos.
    """
    r = riesgo_estadistico("trabajo electrico en vivienda")
    categorias = {d["categoria"] for d in r["desglose"]}
    assert any("ELECTRICIDAD" in normalizar(c) for c in categorias)
    assert any("CORRIENTE ELECTRICA" in normalizar(c) for c in categorias)
    assert r["total_accidentes_mortales"] > 100


@necesita_csv
def test_sector_con_acento_filtra_igual_que_sin_acento():
    con_acento = riesgo_estadistico("trabajo electrico", "construcción")
    sin_acento = riesgo_estadistico("trabajo electrico", "construccion")
    assert con_acento["total_accidentes_mortales"] == sin_acento["total_accidentes_mortales"]
    assert con_acento["total_accidentes_mortales"] > 0


@necesita_csv
def test_sector_acota_el_total():
    todos = riesgo_estadistico("trabajo electrico")["total_accidentes_mortales"]
    solo_construccion = riesgo_estadistico("trabajo electrico", "construccion")[
        "total_accidentes_mortales"
    ]
    assert 0 < solo_construccion < todos


@necesita_csv
def test_actividad_no_mapeada_no_devuelve_el_total_del_dataset():
    """Regla 8 del plan: antes no dar cifra que dar una que no corresponde.

    Sin este caso, 'pintar una pared' devolvia las 2172 muertes del dataset
    completo, y el modelo lo habria leido como muertes por pintar paredes.
    """
    r = riesgo_estadistico("pintar una pared")
    assert r["total_accidentes_mortales"] is None
    assert r["desglose"] == []
    assert "no asumir que el riesgo es cero" in r["nota"]


@necesita_csv
def test_desglose_ordenado_de_mayor_a_menor():
    casos = [d["casos"] for d in riesgo_estadistico("trabajo electrico")["desglose"]]
    assert casos == sorted(casos, reverse=True)


# --- Cuando falta el archivo ---

def test_sin_csv_avisa_donde_ponerlo(monkeypatch, tmp_path):
    from app.data import mtpe

    mtpe._conexion.cache_clear()
    monkeypatch.setattr(settings, "mtpe_accidentes_csv", str(tmp_path / "no_existe.csv"))
    with pytest.raises(DatosNoDisponibles) as e:
        riesgo_estadistico("trabajo electrico")
    assert "data/README.md" in str(e.value)
    mtpe._conexion.cache_clear()


# --- T35 (P1): enfermedades ocupacionales ---

hay_csv_enf = Path(settings.mtpe_enfermedades_csv).is_file()
necesita_enf = pytest.mark.skipif(
    not hay_csv_enf, reason="falta el CSV de enfermedades en data/mtpe/"
)


@necesita_enf
def test_enfermedades_por_sector_devuelve_el_desglose():
    from app.data.mtpe import enfermedades_por_sector

    r = enfermedades_por_sector("construcción")
    assert r is not None
    assert r["total_casos"] > 0
    assert r["desglose"]
    assert "enfermedades ocupacionales" in r["fuente"].lower()
    assert r["licencia"] == "ODC-By 1.0"


@necesita_enf
def test_enfermedades_sector_inexistente_devuelve_none():
    from app.data.mtpe import enfermedades_por_sector

    assert enfermedades_por_sector("sector que no existe") is None


@necesita_enf
def test_riesgo_con_sector_adjunta_las_enfermedades():
    r = riesgo_estadistico("trabajo electrico", "construccion")
    assert "enfermedades_ocupacionales" in r
    assert r["enfermedades_ocupacionales"]["total_casos"] > 0


@necesita_enf
def test_riesgo_sin_sector_no_adjunta_enfermedades():
    """Sin sector no se pueden cruzar: el dataset no tiene forma ni agente."""
    assert "enfermedades_ocupacionales" not in riesgo_estadistico("trabajo electrico")
