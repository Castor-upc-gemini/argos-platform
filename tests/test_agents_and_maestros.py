"""Tests de agentes ADK, tools, Search grounding, fallback y SQLite maestros (T16–T25)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google.adk.tools import AgentTool
from google.adk.tools.google_search_tool import GoogleSearchTool
import pytest

from app.agents import diagnostico_agent, precios_agent
from app.main import app
from app.schemas.diagnostico import (
    BanderasSeguridad,
    DiagnosticoAgenteOutput,
    DiagnosticoResponse,
    MaterialRequeridoAgente,
    ProblemaDiagnostico,
    SemaforoSeguridad,
)
from app.schemas.maestros import MaestrosDemoResponse
from eval.diagnostico_demo.probar_demo import generar_fotos_demo

API_KEY = "test-argos-secret-key"


@pytest.fixture(autouse=True)
def _setup_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ARGOS_API_KEY", API_KEY)
    monkeypatch.setenv("GEMINI_FLASH_MODEL", "gemini-3-flash-preview")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test_maestros.db"))


def test_arquitectura_agentes_adk_y_cableado_tools() -> None:
    root = diagnostico_agent.get_root_agent()
    assert root.name == "diagnostico_agent"
    assert root.model == "gemini-3-flash-preview"
    assert root.output_schema is DiagnosticoAgenteOutput

    # Verifica cableado de consultar_norma, riesgo_estadistico y AgentTool(precios_agent)
    assert diagnostico_agent.tool_consultar_norma in root.tools
    assert diagnostico_agent.tool_consultar_riesgo_estadistico in root.tools
    agent_tools = [t for t in root.tools if isinstance(t, AgentTool)]
    assert len(agent_tools) == 1
    assert agent_tools[0].agent.name == "precios_agent"
    assert agent_tools[0].propagate_grounding_metadata is True
    assert any(isinstance(t, GoogleSearchTool) for t in agent_tools[0].agent.tools)


def test_t17_riesgo_del_mtpe_con_los_datos_reales_integrados() -> None:
    """T17 contra la implementacion real de dev3, sin simular nada.

    Antes de integrar, este test comprobaba que los stubs degradaran a
    `encontrado: false`. Ya integrado, lo que hay que comprobar es lo contrario: que la
    cifra del MTPE llega y queda en el collector, que es lo que termina en la respuesta
    del endpoint.

    Se salta si no estan los CSV del MTPE: `data/` no se versiona.
    """
    collector = diagnostico_agent._CollectorEjecucion()
    token = diagnostico_agent._COLLECTOR_CTX.set(collector)
    try:
        respuesta = diagnostico_agent.tool_consultar_riesgo_estadistico(
            "trabajo electrico", "construccion"
        )
    finally:
        diagnostico_agent._COLLECTOR_CTX.reset(token)

    if respuesta.get("total_accidentes_mortales") is None:
        pytest.skip("Sin los CSV del MTPE en data/ (no se versionan).")

    assert respuesta["total_accidentes_mortales"] > 0
    assert respuesta["desglose"]
    assert collector.riesgo is not None
    assert (
        collector.riesgo.total_accidentes_mortales
        == respuesta["total_accidentes_mortales"]
    )
    # La cifra siempre va con su fuente y su periodo: es un dato publico citado.
    assert collector.riesgo.fuente
    assert collector.riesgo.periodo


def test_fallback_precios_demo_sin_url_y_nota_ejemplo(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fallar(*args, **kwargs):
        raise RuntimeError("Fallo simulado de red en Search grounding")

    monkeypatch.setattr(precios_agent, "InMemoryRunner", _fallar)
    requeridos = [
        MaterialRequeridoAgente(
            nombre="Tomacorriente doble con tierra",
            cantidad=2,
            unidad="unidad",
        ),
        MaterialRequeridoAgente(
            nombre="Cinta aislante",
            cantidad=1,
            unidad="rollo",
        ),
    ]
    materiales, presupuesto = asyncio.run(
        precios_agent.cotizar_materiales_con_grounding(requeridos)
    )

    assert len(materiales) == 2
    assert all(m.fuente_url is None for m in materiales)
    assert presupuesto.moneda == "PEN"
    assert presupuesto.nota == "Precio de ejemplo"
    assert presupuesto.min == materiales[0].precio_min * 2 + materiales[1].precio_min * 1
    assert presupuesto.max == materiales[0].precio_max * 2 + materiales[1].precio_max * 1


def test_extraccion_fuente_url_desde_grounding_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeSessionService:
        async def create_session(self, **kwargs) -> None:
            return None

    class _FakeRunner:
        def __init__(self, *args, **kwargs) -> None:
            self.session_service = _FakeSessionService()

        async def run_async(self, **kwargs):
            grounding = SimpleNamespace(
                grounding_chunks=[
                    SimpleNamespace(
                        web=SimpleNamespace(
                            uri="https://www.sodimac.com.pe/sodimac-pe/product/12345",
                            title="Sodimac Perú",
                        )
                    )
                ]
            )
            content = SimpleNamespace(
                parts=[
                    SimpleNamespace(
                        text='{"materiales": [{"nombre": "Tomacorriente doble", "precio_min": 18, "precio_max": 26}]}',
                        thought=False,
                    )
                ]
            )
            yield SimpleNamespace(grounding_metadata=grounding, content=content)

        async def close(self) -> None:
            return None

    monkeypatch.setattr(precios_agent, "InMemoryRunner", _FakeRunner)
    requeridos = [
        MaterialRequeridoAgente(nombre="Tomacorriente doble", cantidad=3, unidad="unidad")
    ]
    materiales, presupuesto = asyncio.run(
        precios_agent.cotizar_materiales_con_grounding(requeridos)
    )

    assert len(materiales) == 1
    assert materiales[0].fuente_url == "https://www.sodimac.com.pe/sodimac-pe/product/12345"
    assert presupuesto.min == 54
    assert presupuesto.max == 78
    assert presupuesto.nota == "Precios referenciales con fuente"


def test_orquestacion_adk_e2e_con_pasaje_literal_reglas_y_maestros(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARGOS_MOCK", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-gemini-key")

    # Simulamos respuesta literal de la tool consultar_norma de Dev 3
    pasaje_literal = (
        "Artículo 3.3.- Las instalaciones eléctricas en edificaciones están reguladas por "
        "el Código Nacional de Electricidad - Utilización."
    )
    def _consultar_norma_de_dev3(consulta: str, codigo_norma: str | None = None) -> dict:
        """Misma firma y contrato que `app.rag.file_search.consultar_norma` en dev3."""
        return {
            "encontrado": True,
            "resultados": [
                {
                    "codigo": "RNE EM.010",
                    "titulo": "Instalaciones eléctricas interiores",
                    "pasaje": pasaje_literal,
                    "fuente": "Reglamento Nacional de Edificaciones, Norma EM.010",
                }
            ],
            "latencia_ms": 120,
        }

    monkeypatch.setattr(
        diagnostico_agent,
        "_resolver_tool",
        lambda candidatas: (
            _consultar_norma_de_dev3
            if candidatas is diagnostico_agent.CANDIDATAS_CONSULTAR_NORMA
            else None
        ),
    )

    # Simulamos el turno del agente raíz devolviendo verde pese a una bandera activa
    # para verificar que safety/rules.py lo fuerza a rojo y agrega maestros_sugeridos.
    async def _fake_raiz(**kwargs) -> DiagnosticoAgenteOutput:
        return DiagnosticoAgenteOutput(
            problema=ProblemaDiagnostico(
                titulo="Intervención en barras del tablero general",
                descripcion="Cables sueltos junto a las barras del tablero general.",
                categoria="electricidad",
            ),
            banderas=BanderasSeguridad(
                involucra_gas=False,
                involucra_tablero_general=True,
                trabajo_en_altura_sin_proteccion=False,
            ),
            semaforo=SemaforoSeguridad(
                nivel="verde",
                motivo="El modelo se equivocó y dijo verde.",
                forzado_por_regla=None,
            ),
            epp=["Guantes dieléctricos", "Careta facial"],
            consulta_norma="protección en tableros eléctricos",
            codigo_norma="EM.010",
            actividad_riesgo="trabajo eléctrico",
            materiales_requeridos=[
                MaterialRequeridoAgente(
                    nombre="Llave termomagnética",
                    cantidad=1,
                    unidad="unidad",
                )
            ],
        )

    monkeypatch.setattr(diagnostico_agent, "_ejecutar_agente_raiz", _fake_raiz)

    fotos = generar_fotos_demo()
    with TestClient(app) as client:
        resp = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": (fotos[1].name, fotos[1].read_bytes(), "image/png")},
            data={
                "tipo_media": "foto",
                "perfil": "maestro",
                "categoria": "electricidad",
                "descripcion": "Revisar barras del tablero general",
            },
        )

    assert resp.status_code == 200
    parsed = DiagnosticoResponse.model_validate(resp.json())
    assert parsed.semaforo.nivel == "rojo"
    assert parsed.semaforo.forzado_por_regla == "tablero_general"
    assert len(parsed.normas) == 1
    assert parsed.normas[0].pasaje == pasaje_literal
    assert parsed.riesgo_estadistico is None
    assert len(parsed.maestros_sugeridos) >= 1
    assert all(m.es_ficticio is True for m in parsed.maestros_sugeridos)


def test_get_v1_maestros_sqlite_con_datos_demostracion() -> None:
    with TestClient(app) as client:
        sin_key = client.get("/v1/maestros")
        todos = client.get("/v1/maestros", headers={"X-Argos-Key": API_KEY})
        elec = client.get(
            "/v1/maestros?categoria=electricidad",
            headers={"X-Argos-Key": API_KEY},
        )
        cat_invalida = client.get(
            "/v1/maestros?categoria=carpinteria",
            headers={"X-Argos-Key": API_KEY},
        )

    assert sin_key.status_code == 401
    assert todos.status_code == 200
    parsed_todos = MaestrosDemoResponse.model_validate(todos.json())
    assert parsed_todos.datos_de_demostracion is True
    assert len(parsed_todos.maestros) >= 5
    assert all(m.es_ficticio is True for m in parsed_todos.maestros)

    assert elec.status_code == 200
    parsed_elec = MaestrosDemoResponse.model_validate(elec.json())
    assert parsed_elec.datos_de_demostracion is True
    assert len(parsed_elec.maestros) == 2
    assert all("electricista" in m.oficio.lower() for m in parsed_elec.maestros)

    assert cat_invalida.status_code == 422
    assert cat_invalida.json()["error"]["codigo"] == "PARAMETROS_INVALIDOS"


def test_extraccion_fuente_url_con_tipos_reales_del_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    """T18: la extracción funciona sobre los objetos reales de ADK/google-genai, no solo mocks.

    El test anterior arma el evento con `SimpleNamespace`, así que pasaría incluso si el
    nombre del atributo no coincidiera con el del SDK. Acá se usan `adk.events.Event`,
    `types.GroundingMetadata`, `GroundingChunk` y `GroundingChunkWeb` de verdad.
    """
    from google.adk.events import Event
    from google.genai import types

    url = "https://www.promart.pe/producto/cinta-aislante-3m/123"
    grounding = types.GroundingMetadata(
        grounding_chunks=[
            types.GroundingChunk(web=types.GroundingChunkWeb(uri=url, title="Promart"))
        ]
    )

    # 1) El extractor entiende el tipo real del SDK.
    assert precios_agent.extraer_urls_grounding(grounding) == [url]

    # 2) Y lo encuentra en el lugar donde ADK lo publica: Event.grounding_metadata.
    evento = Event(
        author="precios_agent",
        grounding_metadata=grounding,
        content=types.Content(
            role="model",
            parts=[
                types.Part.from_text(
                    text='{"materiales": [{"nombre": "Cinta aislante", '
                    '"precio_min": 7, "precio_max": 11}]}'
                )
            ],
        ),
    )
    assert "grounding_metadata" in Event.model_fields
    assert precios_agent.extraer_urls_grounding(evento.grounding_metadata) == [url]

    class _FakeSessionService:
        async def create_session(self, **kwargs) -> None:
            return None

    class _FakeRunner:
        def __init__(self, *args, **kwargs) -> None:
            self.session_service = _FakeSessionService()

        async def run_async(self, **kwargs):
            yield evento

        async def close(self) -> None:
            return None

    precios_agent.reiniciar_cooldown_grounding()
    monkeypatch.setattr(precios_agent, "InMemoryRunner", _FakeRunner)

    materiales, presupuesto = asyncio.run(
        precios_agent.cotizar_materiales_con_grounding(
            [MaterialRequeridoAgente(nombre="Cinta aislante", cantidad=2, unidad="rollo")]
        )
    )

    assert materiales[0].fuente_url == url
    assert presupuesto.nota == precios_agent.NOTA_GROUNDING
    assert presupuesto.min == 14
    assert presupuesto.max == 22


def test_segundo_intento_cuando_el_primer_turno_viene_sin_fuentes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T18: si Gemini busca pero no adjunta `grounding_chunks`, se reintenta antes del fallback."""
    url = "https://www.maestro.com.pe/producto/tubo-pvc/987"
    consultas: list[str] = []

    class _FakeSessionService:
        async def create_session(self, **kwargs) -> None:
            return None

    class _FakeRunner:
        def __init__(self, *args, **kwargs) -> None:
            self.session_service = _FakeSessionService()

        async def run_async(self, **kwargs):
            consulta = kwargs["new_message"].parts[0].text
            consultas.append(consulta)
            # El primer turno trae search_entry_point pero ningún chunk.
            grounding = (
                SimpleNamespace(grounding_chunks=None)
                if len(consultas) == 1
                else SimpleNamespace(
                    grounding_chunks=[SimpleNamespace(web=SimpleNamespace(uri=url))]
                )
            )
            yield SimpleNamespace(
                grounding_metadata=grounding,
                content=SimpleNamespace(
                    parts=[
                        SimpleNamespace(
                            text='{"materiales": [{"nombre": "Tubo PVC", '
                            '"precio_min": 8, "precio_max": 12}]}',
                            thought=False,
                        )
                    ]
                ),
            )

        async def close(self) -> None:
            return None

    precios_agent.reiniciar_cooldown_grounding()
    monkeypatch.setattr(precios_agent, "InMemoryRunner", _FakeRunner)

    materiales, presupuesto = asyncio.run(
        precios_agent.cotizar_materiales_con_grounding(
            [MaterialRequeridoAgente(nombre="Tubo PVC", cantidad=1, unidad="unidad")]
        )
    )

    assert len(consultas) == 2, "debe reintentar una sola vez"
    assert consultas[1] == precios_agent.construir_consulta_corta(
        [MaterialRequeridoAgente(nombre="Tubo PVC", cantidad=1, unidad="unidad")]
    )
    assert materiales[0].fuente_url == url
    assert presupuesto.nota == precios_agent.NOTA_GROUNDING


def test_t17_usa_las_tools_de_dev3_con_su_estructura_y_firmas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T17: el cableado encuentra las tools en `app.rag.file_search` y `app.data.mtpe`.

    En `feature/dev3-datos-rag` las implementaciones no están en `app/tools/` sino en
    `app/rag/file_search.py` y `app/data/mtpe.py`, y reciben `codigo_norma` / `sector`
    como parámetros propios. Este test simula esa estructura para comprobar que, al
    integrar, el agente llama a las firmas correctas y la cita literal y la cifra del
    MTPE llegan al collector sin tocar `diagnostico_agent`.
    """
    import sys
    import types as _types

    recibido: dict[str, object] = {}

    def _consultar_norma(consulta: str, codigo_norma: str | None = None) -> dict:
        recibido["norma"] = (consulta, codigo_norma)
        return {
            "encontrado": True,
            "resultados": [
                {
                    "codigo": "RNE EM.010",
                    "titulo": "Instalaciones eléctricas interiores",
                    "pasaje": "Artículo 3.3.- Las instalaciones eléctricas...",
                    "fuente": "Reglamento Nacional de Edificaciones, Norma EM.010",
                }
            ],
        }

    def _riesgo_estadistico(actividad: str, sector: str | None = None) -> dict:
        recibido["riesgo"] = (actividad, sector)
        # Contrato §7.3 de dev3: plano, sin envolver en "datos".
        return {
            "actividad": actividad,
            "periodo": "2012-2024",
            "total_accidentes_mortales": 412,
            "desglose": [{"categoria": "Electricidad", "casos": 120}],
            "fuente": "MTPE, Plataforma Nacional de Datos Abiertos",
            "licencia": "ODC-By 1.0",
        }

    mod_rag = _types.ModuleType("app.rag.file_search")
    mod_rag.consultar_norma = _consultar_norma
    mod_mtpe = _types.ModuleType("app.data.mtpe")
    mod_mtpe.riesgo_estadistico = _riesgo_estadistico
    monkeypatch.setitem(sys.modules, "app.rag.file_search", mod_rag)
    monkeypatch.setitem(sys.modules, "app.data.mtpe", mod_mtpe)

    collector = diagnostico_agent._CollectorEjecucion()
    token = diagnostico_agent._COLLECTOR_CTX.set(collector)
    try:
        respuesta_norma = diagnostico_agent.tool_consultar_norma(
            "puesta a tierra en tomacorrientes", "EM.010"
        )
        respuesta_riesgo = diagnostico_agent.tool_consultar_riesgo_estadistico(
            "trabajo eléctrico", "construcción"
        )
    finally:
        diagnostico_agent._COLLECTOR_CTX.reset(token)

    # Las firmas de dev3 se usan como parámetros, no concatenando en el texto.
    assert recibido["norma"] == ("puesta a tierra en tomacorrientes", "EM.010")
    assert recibido["riesgo"] == ("trabajo eléctrico", "construcción")

    assert respuesta_norma["encontrado"] is True
    assert respuesta_riesgo["total_accidentes_mortales"] == 412

    # Y lo recolectado es lo que termina en la respuesta del endpoint.
    assert len(collector.normas) == 1
    assert collector.normas[0].codigo == "RNE EM.010"
    assert collector.riesgo is not None
    assert collector.riesgo.total_accidentes_mortales == 412
    assert collector.riesgo.licencia == "ODC-By 1.0"


def test_t17_no_tumba_el_diagnostico_si_la_tool_de_dev3_falla(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un store mal configurado o sin datos no puede romper el diagnóstico."""
    import sys
    import types as _types

    def _explota(consulta: str, codigo_norma: str | None = None) -> dict:
        raise RuntimeError("FILE_SEARCH_STORE no configurado")

    mod_rag = _types.ModuleType("app.rag.file_search")
    mod_rag.consultar_norma = _explota
    monkeypatch.setitem(sys.modules, "app.rag.file_search", mod_rag)

    respuesta = diagnostico_agent.tool_consultar_norma("altura de tomacorriente", "EM.010")

    assert respuesta["encontrado"] is False
    assert respuesta["resultados"] == []
