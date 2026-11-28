"""Tests de reintentos ante 429/503 de Gemini y error uniforme de la sección 7."""

from __future__ import annotations

import asyncio

from pathlib import Path

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
import pytest

from app.agents import diagnostico_agent, precios_agent
from app.agents.reintentos import (
    CODIGOS_REINTENTABLES,
    MAX_REINTENTOS,
    codigo_saturacion_gemini,
)
from app.main import app
from app.routers import diagnosticos as diagnosticos_router
from app.schemas.diagnostico import ErrorResponse

API_KEY = "test-argos-secret-key"
FOTO_DEMO = Path(__file__).resolve().parents[1] / "eval" / "diagnostico_demo" / "real_01.jpg"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ARGOS_API_KEY", API_KEY)
    monkeypatch.setenv("ARGOS_MOCK", "0")
    monkeypatch.setenv("GEMINI_FLASH_MODEL", "gemini-3-flash-preview")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))


def _error_api(codigo: int) -> genai_errors.APIError:
    return genai_errors.APIError(codigo, {"error": {"code": codigo, "message": "x"}})


def _assert_reintentos(agent) -> None:
    retry = agent.generate_content_config.http_options.retry_options
    assert retry.attempts == 1 + MAX_REINTENTOS == 3
    assert sorted(retry.http_status_codes) == [429, 503]


def test_agente_de_diagnostico_configura_maximo_dos_reintentos_429_503() -> None:
    _assert_reintentos(diagnostico_agent.get_root_agent())
    _assert_reintentos(diagnostico_agent.build_diagnostico_agent(con_tools=False))


def test_precios_agent_no_reintenta_porque_tiene_fallback_inmediato() -> None:
    """El presupuesto cae al fallback de T21 al instante: reintentar un 429 solo suma latencia."""
    retry = precios_agent.build_precios_agent().generate_content_config.http_options.retry_options
    assert retry.attempts == 1


def test_modo_backend_un_solo_turno_sin_tools() -> None:
    agent = diagnostico_agent.build_diagnostico_agent(con_tools=False)
    assert agent.tools == []
    assert agent.output_schema is diagnostico_agent.DiagnosticoAgenteOutput


@pytest.mark.parametrize("codigo", CODIGOS_REINTENTABLES)
def test_detecta_429_503_envueltos_por_adk(codigo: int) -> None:
    try:
        try:
            raise _error_api(codigo)
        except genai_errors.APIError as interno:
            raise RuntimeError("Dynamic node diagnostico_agent failed") from interno
    except RuntimeError as externo:
        assert codigo_saturacion_gemini(externo) == codigo
    assert codigo_saturacion_gemini(_error_api(400)) is None
    assert codigo_saturacion_gemini(ValueError("otro")) is None


@pytest.mark.parametrize("codigo", CODIGOS_REINTENTABLES)
def test_endpoint_responde_formato_seccion_7_ante_saturacion(
    monkeypatch: pytest.MonkeyPatch, codigo: int
) -> None:
    async def _saturado(**kwargs):
        raise RuntimeError("fallo del nodo") from _error_api(codigo)

    monkeypatch.setattr(diagnosticos_router, "ejecutar_diagnostico_completo", _saturado)
    with TestClient(app) as client:
        resp = client.post(
            "/v1/diagnosticos",
            headers={"X-Argos-Key": API_KEY},
            files={"media": ("real_01.jpg", FOTO_DEMO.read_bytes(), "image/jpeg")},
            data={"tipo_media": "foto", "perfil": "hogar"},
        )

    assert resp.status_code == codigo
    body = ErrorResponse.model_validate(resp.json())
    assert body.error.codigo == "ERROR_DIAGNOSTICO"
    assert f"HTTP {codigo}" in body.error.mensaje
    assert set(resp.json()) == {"error"}


def test_esquema_del_agente_sin_claves_que_vertex_rechaza() -> None:
    """T26: el JSON Schema de DiagnosticoAgenteOutput no puede llevar gt/ge/lt/le.

    Agent Engine valida el esquema del agente y rechaza esas claves con `extra_forbidden`,
    así que un `Field(gt=...)` sobre una unión `int | float` rompe el despliegue. Pydantic
    emite `minimum`/`maximum` cuando la restricción va sobre un tipo simple.
    """
    from app.schemas.diagnostico import DiagnosticoAgenteOutput

    prohibidas = {"gt", "ge", "lt", "le"}
    encontradas: list[str] = []

    def _revisar(nodo: object, ruta: str = "") -> None:
        if isinstance(nodo, dict):
            for clave, valor in nodo.items():
                if clave in prohibidas:
                    encontradas.append(f"{ruta}.{clave}" if ruta else str(clave))
                _revisar(valor, f"{ruta}.{clave}" if ruta else str(clave))
        elif isinstance(nodo, list):
            for indice, valor in enumerate(nodo):
                _revisar(valor, f"{ruta}[{indice}]")

    _revisar(DiagnosticoAgenteOutput.model_json_schema())
    assert not encontradas, f"claves no soportadas por Vertex en el esquema: {encontradas}"


def test_material_requerido_sigue_exigiendo_cantidad_positiva() -> None:
    from pydantic import ValidationError

    from app.schemas.diagnostico import MaterialRequeridoAgente

    assert MaterialRequeridoAgente(nombre="Cinta", cantidad=1, unidad="rollo").cantidad == 1
    for invalida in (0, -1):
        with pytest.raises(ValidationError):
            MaterialRequeridoAgente(nombre="Cinta", cantidad=invalida, unidad="rollo")


def test_cadena_de_modelos_usa_el_respaldo_cuando_el_principal_esta_saturado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si el modelo principal devuelve 503, el diagnóstico sigue con el siguiente de la cadena."""
    monkeypatch.setenv("GEMINI_FLASH_MODEL", "modelo-saturado")
    monkeypatch.setenv("GEMINI_FLASH_FALLBACK_MODELS", "modelo-de-respaldo")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-gemini-key")

    from app.schemas.diagnostico import (
        BanderasSeguridad,
        DiagnosticoAgenteOutput,
        ProblemaDiagnostico,
        SemaforoSeguridad,
    )

    usados: list[str] = []

    async def _raiz(**kwargs):
        modelo = kwargs["model_name"]
        usados.append(modelo)
        if modelo == "modelo-saturado":
            raise _error_api(503)
        return DiagnosticoAgenteOutput(
            problema=ProblemaDiagnostico(
                titulo="Tomacorriente flojo",
                descripcion="Sin línea a tierra.",
                categoria="electricidad",
            ),
            banderas=BanderasSeguridad(
                involucra_gas=False,
                involucra_tablero_general=False,
                trabajo_en_altura_sin_proteccion=False,
            ),
            semaforo=SemaforoSeguridad(nivel="amarillo", motivo="Cortar el circuito."),
            epp=["Guantes dieléctricos"],
        )

    monkeypatch.setattr(diagnostico_agent, "_ejecutar_agente_raiz", _raiz)

    resultado = asyncio.run(
        diagnostico_agent.ejecutar_diagnostico_completo(
            media_bytes=FOTO_DEMO.read_bytes(),
            content_type="image/jpeg",
            tipo_media="foto",
            perfil="hogar",
            descripcion="El tomacorriente está flojo",
        )
    )

    assert usados == ["modelo-saturado", "modelo-de-respaldo"]
    assert resultado.semaforo.nivel == "amarillo"


def test_cortocircuito_de_grounding_evita_consultar_tras_un_429(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tras un 429 de grounding, el siguiente presupuesto va al fallback sin llamar al agente."""
    from app.schemas.diagnostico import MaterialRequeridoAgente

    precios_agent.reiniciar_cooldown_grounding()
    requeridos = [MaterialRequeridoAgente(nombre="Cinta aislante", cantidad=1, unidad="rollo")]

    llamadas: list[str] = []

    class _RunnerQueFalla:
        def __init__(self, *args, **kwargs) -> None:
            llamadas.append("construido")

        async def __call__(self, *args, **kwargs):  # pragma: no cover
            raise AssertionError("no debería ejecutarse")

    def _build_que_falla(*args, **kwargs):
        llamadas.append("build")
        raise _error_api(429)

    monkeypatch.setattr(precios_agent, "build_precios_agent", _build_que_falla)

    # 1ª vez: intenta, recibe 429 y cae al fallback marcando el cortocircuito.
    _, presupuesto = asyncio.run(precios_agent.cotizar_materiales_con_grounding(requeridos))
    assert presupuesto.nota == precios_agent.NOTA_FALLBACK
    assert llamadas == ["build"]

    # 2ª vez: ya no vuelve a construir el agente, va directo al fallback.
    _, presupuesto2 = asyncio.run(precios_agent.cotizar_materiales_con_grounding(requeridos))
    assert presupuesto2.nota == precios_agent.NOTA_FALLBACK
    assert llamadas == ["build"]

    precios_agent.reiniciar_cooldown_grounding()
