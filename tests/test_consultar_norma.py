"""Tool consultar_norma (T29, plan seccion 7.3).

Los tests NO llaman a Gemini: simulan la respuesta del SDK. Asi corren en
segundos, no gastan cuota y no dependen de la red ni del store. Lo que se
verifica es lo que puede romperse en nuestro codigo: que el pasaje salga
LITERAL del fragmento y que sin fragmentos se diga encontrado=false.
"""

from types import SimpleNamespace

import pytest

from app.rag import file_search
from app.rag.file_search import StoreNoConfigurado, consultar_norma

PASAJE = (
    "Las instalaciones electricas interiores deben ajustarse a lo establecido "
    "en el Codigo Nacional de Electricidad, siendo obligatorio el cumplimiento "
    "de todas sus prescripciones."
)


def respuesta_falsa(textos, documento="EM.010_Instalaciones_Electricas_Interiores.pdf"):
    chunks = [
        SimpleNamespace(
            retrieved_context=SimpleNamespace(
                text=t, title=documento, document_name=documento
            )
        )
        for t in textos
    ]
    return SimpleNamespace(
        text="resumen del modelo que NO debe aparecer en la respuesta",
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(grounding_chunks=chunks)
            )
        ],
    )


@pytest.fixture
def gemini_simulado(monkeypatch):
    """Evita la llamada real y deja fijar que devuelve el SDK."""
    monkeypatch.setattr(file_search.settings, "gemini_api_key", "clave-de-prueba")
    monkeypatch.setattr(file_search.settings, "file_search_store", "fileSearchStores/x")
    monkeypatch.setattr(file_search.settings, "gemini_flash_model", "modelo-de-prueba")

    capturado = {}

    def falso_cliente():
        def generate_content(*, model, contents, config):
            capturado["model"] = model
            capturado["config"] = config
            return capturado["respuesta"]

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    monkeypatch.setattr(file_search, "_cliente", falso_cliente)
    return capturado


def test_pasaje_es_literal_del_fragmento(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    r = consultar_norma("obligatoriedad del CNE")

    assert r["encontrado"] is True
    assert r["resultados"][0]["pasaje"] == PASAJE
    # el texto redactado por el modelo no se filtra a la respuesta
    assert "resumen del modelo" not in str(r)


def test_codigo_y_fuente_salen_de_la_tabla_no_del_modelo(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    res = consultar_norma("algo")["resultados"][0]

    assert res["codigo"] == "RNE EM.010"
    assert res["titulo"] == "Instalaciones Electricas Interiores"
    assert "Reglamento Nacional de Edificaciones" in res["fuente"]


def test_sin_fragmentos_dice_que_no_encontro(gemini_simulado):
    """Regla 8: antes decir que no encontro la norma que inventarla."""
    gemini_simulado["respuesta"] = respuesta_falsa([])
    r = consultar_norma("cual es el precio del dolar")

    assert r["encontrado"] is False
    assert r["resultados"] == []


def test_fragmentos_repetidos_no_se_duplican(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE, PASAJE, "otro texto"])
    r = consultar_norma("algo")
    assert len(r["resultados"]) == 2


def test_thinking_apagado_y_respuesta_acotada(gemini_simulado):
    """Con thinking la misma consulta pasa de ~4,6 s a ~17 s: medido."""
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    consultar_norma("algo")

    cfg = gemini_simulado["config"]
    assert cfg.thinking_config.thinking_budget == 0
    assert cfg.max_output_tokens == file_search.MAX_TOKENS_RESPUESTA


def test_codigo_norma_arma_el_filtro_de_metadatos(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    consultar_norma("algo", "is.010")

    filtro = gemini_simulado["config"].tools[0].file_search.metadata_filter
    assert filtro == 'codigo="RNE IS.010"'


def test_sin_codigo_no_hay_filtro(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    consultar_norma("algo")
    assert gemini_simulado["config"].tools[0].file_search.metadata_filter is None


def test_devuelve_latencia(gemini_simulado):
    gemini_simulado["respuesta"] = respuesta_falsa([PASAJE])
    assert isinstance(consultar_norma("algo")["latencia_ms"], int)


def test_sin_store_configurado_avisa_como_arreglarlo(monkeypatch):
    monkeypatch.setattr(file_search.settings, "gemini_api_key", "clave")
    monkeypatch.setattr(file_search.settings, "file_search_store", "")
    with pytest.raises(StoreNoConfigurado) as e:
        consultar_norma("algo")
    assert "ingest_normas" in str(e.value)
