"""Agente raíz ADK multimodal de diagnóstico y orquestación (T16, T17, T18, T25, T26)."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
import importlib
import inspect
import io
import logging
import os
from pathlib import Path
import time
import uuid

from google import genai
from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types

from app.agents.precios_agent import (
    build_precios_agent_tool,
    construir_materiales_fallback,
    cotizar_materiales_con_grounding,
)
from app.agents.reintentos import codigo_saturacion_gemini, config_generacion_con_reintentos
from app.config import get_gemini_flash_model, get_gemini_flash_models, settings
from app.db.init import listar_maestros_demo
from app.safety.rules import aplicar_reglas_seguridad
from app.schemas.diagnostico import (
    AVISO_LEGAL_OFICIAL,
    CategoriaOficio,
    DiagnosticoAgenteOutput,
    DiagnosticoResponse,
    MaestroSugerido,
    NormaCitada,
    PerfilUsuario,
    RiesgoEstadistico,
    TipoMedia,
)
logger = logging.getLogger(__name__)

# T17: la implementación real de estas dos tools es de Dev 3, y su ubicación cambia entre
# ramas. En `feature/dev2-tablero` son los stubs de `app/tools/`; en
# `feature/dev3-datos-rag` viven en `app/rag/file_search.py` (File Search del RNE) y
# `app/data/mtpe.py` (DuckDB sobre el CSV del MTPE), con el mismo contrato de respuesta.
# Se resuelven al llamar, probando primero la implementación real, para que el cableado
# siga funcionando antes y después de la integración sin tocar este archivo.
CANDIDATAS_CONSULTAR_NORMA: tuple[tuple[str, str], ...] = (
    ("app.rag.file_search", "consultar_norma"),
    ("app.tools.consultar_norma", "consultar_norma"),
)
CANDIDATAS_RIESGO: tuple[tuple[str, str], ...] = (
    ("app.data.mtpe", "riesgo_estadistico"),
    ("app.tools.riesgo_actividad", "riesgo_actividad"),
)


def _resolver_tool(candidatas: tuple[tuple[str, str], ...]) -> Callable[..., dict] | None:
    """Devuelve la primera implementación disponible entre las rutas candidatas."""
    for modulo, funcion in candidatas:
        try:
            mod = importlib.import_module(modulo)
        except ImportError:
            continue
        fn = getattr(mod, funcion, None)
        if callable(fn):
            return fn
    return None


def _acepta(fn: Callable[..., object], parametro: str) -> bool:
    """True si `fn` declara ese parámetro (las firmas difieren entre ramas)."""
    try:
        return parametro in inspect.signature(fn).parameters
    except (TypeError, ValueError):  # pragma: no cover - builtins sin firma
        return False

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
FILES_API_THRESHOLD_BYTES = 15 * 1024 * 1024  # >15 MB sube vía Files API


@dataclass
class _CollectorEjecucion:
    normas: list[NormaCitada] = field(default_factory=list)
    riesgo: RiesgoEstadistico | None = None


_COLLECTOR_CTX: ContextVar[_CollectorEjecucion | None] = ContextVar(
    "_COLLECTOR_CTX", default=None
)


def tool_consultar_norma(consulta: str, codigo_norma: str | None = None) -> dict:
    """Consulta el RNE (EM.010, IS.010, E.070) y devuelve pasajes literales con fuente.

    Usa la implementación de Dev 3 (T29). Si todavía es el stub que lanza
    `NotImplementedError`, o si falla la consulta al store, devuelve `encontrado: False`
    para no inventar normas nunca.
    """
    sin_resultado = {"encontrado": False, "resultados": [], "latencia_ms": 0}
    fn = _resolver_tool(CANDIDATAS_CONSULTAR_NORMA)
    if fn is None:
        logger.warning("consultar_norma no está disponible en esta rama.")
        return sin_resultado

    try:
        if _acepta(fn, "codigo_norma"):
            respuesta = fn(consulta, codigo_norma=codigo_norma)
        else:
            pregunta = f"[{codigo_norma}] {consulta}".strip() if codigo_norma else consulta
            respuesta = fn(pregunta)
    except NotImplementedError:
        return sin_resultado
    except Exception as exc:
        # Un store mal configurado o sin red no puede tumbar el diagnóstico: se responde
        # sin norma citada, que es lo seguro.
        logger.warning("consultar_norma falló (%s: %s).", type(exc).__name__, exc)
        return sin_resultado

    collector = _COLLECTOR_CTX.get()
    if isinstance(respuesta, dict) and respuesta.get("encontrado") and collector is not None:
        for item in respuesta.get("resultados", []):
            if not isinstance(item, dict):
                continue
            pasaje = str(item.get("pasaje", "")).strip()
            codigo = str(item.get("codigo", "")).strip()
            titulo = str(item.get("titulo", "")).strip()
            fuente = str(item.get("fuente", "")).strip()
            if pasaje and codigo and fuente:
                cita = NormaCitada(
                    codigo=codigo,
                    titulo=titulo or codigo,
                    pasaje=pasaje,
                    fuente=fuente,
                )
                if cita not in collector.normas:
                    collector.normas.append(cita)
    return respuesta if isinstance(respuesta, dict) else {"encontrado": False, "resultados": []}


def tool_consultar_riesgo_estadistico(
    actividad: str,
    sector: str | None = None,
) -> dict:
    """Consulta accidentes mortales reportados al MTPE para una actividad u oficio.

    Usa la implementación de Dev 3 (T32). Si todavía es el stub que lanza
    `NotImplementedError`, o si no hay datos del MTPE, devuelve `encontrado: False`
    sin inventar cifras.
    """
    sin_resultado = {"encontrado": False, "datos": None}
    fn = _resolver_tool(CANDIDATAS_RIESGO)
    if fn is None:
        logger.warning("riesgo_estadistico no está disponible en esta rama.")
        return sin_resultado

    try:
        if _acepta(fn, "sector"):
            respuesta = fn(actividad, sector=sector)
        else:
            consulta = f"{actividad} ({sector})" if sector else actividad
            respuesta = fn(consulta)
    except NotImplementedError:
        return sin_resultado
    except Exception as exc:
        logger.warning("riesgo_estadistico falló (%s: %s).", type(exc).__name__, exc)
        return sin_resultado

    collector = _COLLECTOR_CTX.get()
    if isinstance(respuesta, dict) and collector is not None:
        candidato = respuesta.get("datos", respuesta)
        if isinstance(candidato, dict) and "total_accidentes_mortales" in candidato:
            try:
                collector.riesgo = RiesgoEstadistico.model_validate(candidato)
            except Exception:
                pass
    return respuesta if isinstance(respuesta, dict) else {"encontrado": False, "datos": None}


NOTA_MODO_BACKEND = (
    "\n\nModo backend: en esta ejecución no tienes tools disponibles. El backend ejecuta "
    "por su cuenta la consulta de norma, el riesgo MTPE y la cotización de precios. "
    "No intentes llamar tools: completa `consulta_norma`, `codigo_norma`, `actividad_riesgo` "
    "y `materiales_requeridos` en la salida estructurada."
)


def build_diagnostico_agent(
    model_name: str | None = None,
    *,
    con_tools: bool = True,
) -> LlmAgent:
    """Construye el agente raíz ADK multimodal con salida estructurada y tools (T16, T17, T18).

    `con_tools=False` se usa en el backend (`ejecutar_diagnostico_completo`): ahí las tools de
    norma, riesgo y precios ya se ejecutan en código después del modelo, así que llamarlas
    dentro del loop solo agrega turnos LLM secuenciales (y una búsqueda de precios duplicada).
    Sin tools, el agente responde en un único turno con `output_schema`.
    """
    modelo = (model_name or get_gemini_flash_model()).strip()
    if not modelo:
        raise ValueError("GEMINI_FLASH_MODEL no está configurado.")

    prompt = (PROMPTS_DIR / "diagnostico_system.txt").read_text(encoding="utf-8")
    if not con_tools:
        return LlmAgent(
            name="diagnostico_agent",
            description=(
                "Analiza foto, video corto o audio de un problema doméstico o de obra en Perú "
                "y emite semáforo, banderas, EPP y materiales requeridos."
            ),
            model=modelo,
            instruction=prompt + NOTA_MODO_BACKEND,
            output_schema=DiagnosticoAgenteOutput,
            generate_content_config=config_generacion_con_reintentos(),
        )

    precios_tool = build_precios_agent_tool(model_name=modelo)

    return LlmAgent(
        name="diagnostico_agent",
        description=(
            "Analiza foto, video corto o audio de un problema doméstico o de obra en Perú, "
            "consulta normas RNE y riesgo MTPE, coordina precios y emite semáforo y banderas."
        ),
        model=modelo,
        instruction=prompt,
        output_schema=DiagnosticoAgenteOutput,
        tools=[
            tool_consultar_norma,
            tool_consultar_riesgo_estadistico,
            precios_tool,
        ],
        generate_content_config=config_generacion_con_reintentos(),
    )


def get_root_agent(model_name: str | None = None) -> LlmAgent:
    """Punto de entrada exportable para despliegue en ADK / Vertex AI Agent Engine (T26)."""
    modelo = (model_name or get_gemini_flash_model()).strip()
    if not modelo:
        raise ValueError(
            "Defina la variable de entorno GEMINI_FLASH_MODEL antes de instanciar root_agent."
        )
    return build_diagnostico_agent(model_name=modelo)


def _construir_part_multimedia(
    media_bytes: bytes,
    content_type: str,
    api_key: str,
) -> tuple[types.Part, str | None]:
    """Usa bytes en línea o sube vía Files API si el archivo se acerca a 20 MB."""
    if len(media_bytes) <= FILES_API_THRESHOLD_BYTES:
        return types.Part.from_bytes(data=media_bytes, mime_type=content_type), None

    client = genai.Client(api_key=api_key)
    uploaded = client.files.upload(
        file=io.BytesIO(media_bytes),
        config=types.UploadFileConfig(mime_type=content_type),
    )
    if not uploaded.uri:
        return types.Part.from_bytes(data=media_bytes, mime_type=content_type), uploaded.name
    return (
        types.Part.from_uri(file_uri=uploaded.uri, mime_type=uploaded.mime_type or content_type),
        uploaded.name,
    )


def _limpiar_archivo_remoto(file_name: str | None, api_key: str) -> None:
    if not file_name or not api_key:
        return
    try:
        client = genai.Client(api_key=api_key)
        client.files.delete(name=file_name)
    except Exception:
        pass


async def _ejecutar_agente_raiz(
    media_bytes: bytes,
    content_type: str,
    tipo_media: TipoMedia,
    perfil: PerfilUsuario,
    categoria: CategoriaOficio | None,
    descripcion: str | None,
    model_name: str,
    api_key: str,
) -> DiagnosticoAgenteOutput:
    """Ejecuta el agente raíz ADK con el archivo multimedia y devuelve DiagnosticoAgenteOutput."""
    if api_key and "GOOGLE_API_KEY" not in os.environ and "GEMINI_API_KEY" not in os.environ:
        os.environ["GEMINI_API_KEY"] = api_key

    agent = build_diagnostico_agent(model_name=model_name, con_tools=False)
    runner = InMemoryRunner(agent=agent, app_name="argos_diagnostico")
    session_id = f"ses_dia_{uuid.uuid4().hex[:12]}"
    user_id = f"usr_{perfil}"
    await runner.session_service.create_session(
        app_name="argos_diagnostico",
        user_id=user_id,
        session_id=session_id,
    )

    media_part, remote_file_name = _construir_part_multimedia(media_bytes, content_type, api_key)
    contexto_usuario = (
        f"Tipo de evidencia: {tipo_media}\n"
        f"Perfil del usuario: {perfil}\n"
        f"Categoría indicada: {categoria or 'no especificada'}\n"
        f"Descripción del usuario: {descripcion or 'sin descripción adicional'}"
    )
    mensaje = types.Content(
        role="user",
        parts=[media_part, types.Part.from_text(text=contexto_usuario)],
    )

    ultimo_texto: str = ""
    salida_estructurada: DiagnosticoAgenteOutput | None = None
    try:
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=mensaje,
        ):
            if getattr(event, "output", None) is not None:
                if isinstance(event.output, DiagnosticoAgenteOutput):
                    salida_estructurada = event.output
                elif isinstance(event.output, dict):
                    salida_estructurada = DiagnosticoAgenteOutput.model_validate(event.output)
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "text", None) and not getattr(part, "thought", False):
                        ultimo_texto = part.text
    finally:
        await runner.close()
        _limpiar_archivo_remoto(remote_file_name, api_key)

    if salida_estructurada is not None:
        return salida_estructurada
    if ultimo_texto:
        return DiagnosticoAgenteOutput.model_validate_json(ultimo_texto)
    raise RuntimeError("El agente raíz ADK no devolvió una salida estructurada válida.")


async def ejecutar_diagnostico_completo(
    *,
    media_bytes: bytes,
    content_type: str,
    tipo_media: TipoMedia,
    perfil: PerfilUsuario,
    categoria: CategoriaOficio | None = None,
    descripcion: str | None = None,
) -> DiagnosticoResponse:
    """Orquesta el flujo completo de diagnóstico, normas, precios, reglas y maestros (P0 + P1)."""
    t0 = time.perf_counter()
    modelos = get_gemini_flash_models()
    if not modelos:
        raise RuntimeError("GEMINI_FLASH_MODEL no está configurado en el entorno.")

    api_key = os.environ.get("GEMINI_API_KEY", settings.gemini_api_key).strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY no está configurada en el entorno.")

    collector = _CollectorEjecucion()
    token = _COLLECTOR_CTX.set(collector)
    try:
        # Recorre la cadena de modelos: si el principal está saturado (429/503) sigue con
        # el siguiente, en vez de tumbar el diagnóstico completo en plena demo.
        analisis: DiagnosticoAgenteOutput | None = None
        modelo_usado = modelos[0]
        for indice, modelo in enumerate(modelos):
            try:
                analisis = await _ejecutar_agente_raiz(
                    media_bytes=media_bytes,
                    content_type=content_type,
                    tipo_media=tipo_media,
                    perfil=perfil,
                    categoria=categoria,
                    descripcion=descripcion,
                    model_name=modelo,
                    api_key=api_key,
                )
                modelo_usado = modelo
                break
            except Exception as exc:
                codigo = codigo_saturacion_gemini(exc)
                queda_respaldo = indice + 1 < len(modelos)
                if codigo is not None and queda_respaldo:
                    logger.warning(
                        "Modelo %s saturado (HTTP %s); se reintenta con %s.",
                        modelo,
                        codigo,
                        modelos[indice + 1],
                    )
                    continue
                raise

        if analisis is None:  # pragma: no cover - el bucle relanza antes de llegar aquí
            raise RuntimeError("Ningún modelo Flash devolvió un diagnóstico.")

        # Si el modelo indicó una consulta de norma o actividad y aún no invocó la tool,
        # ejecutamos el adaptador en código para garantizar cobertura de RAG / MTPE.
        if not collector.normas and analisis.consulta_norma:
            tool_consultar_norma(
                consulta=analisis.consulta_norma,
                codigo_norma=analisis.codigo_norma,
            )
        if collector.riesgo is None and analisis.actividad_riesgo:
            tool_consultar_riesgo_estadistico(actividad=analisis.actividad_riesgo)

        if analisis.materiales_requeridos:
            materiales, presupuesto = await cotizar_materiales_con_grounding(
                analisis.materiales_requeridos,
                model_name=modelo_usado,
            )
        else:
            materiales, presupuesto = construir_materiales_fallback([])

        latencia_ms = max(1, int((time.perf_counter() - t0) * 1000))
        borrador = DiagnosticoResponse(
            id=f"dia_{uuid.uuid4().hex[:20].upper()}",
            problema=analisis.problema,
            banderas=analisis.banderas,
            semaforo=analisis.semaforo,
            epp=analisis.epp,
            normas=collector.normas,
            materiales=materiales,
            presupuesto=presupuesto,
            riesgo_estadistico=collector.riesgo,
            maestros_sugeridos=[],
            aviso_legal=AVISO_LEGAL_OFICIAL,
            latencia_ms=latencia_ms,
        )

        # Regla no negociable (plan.md §4): safety/rules.py SIEMPRE después del modelo.
        seguro = aplicar_reglas_seguridad(borrador, texto_contexto=descripcion)

        # T25 (plan.md §7.5): maestros_sugeridos solo cuando el semáforo final es rojo.
        if seguro.semaforo.nivel == "rojo":
            maestros_raw = listar_maestros_demo(categoria=seguro.problema.categoria)
            maestros = [MaestroSugerido.model_validate(m) for m in maestros_raw]
            seguro = seguro.model_copy(update={"maestros_sugeridos": maestros})

        return seguro
    finally:
        _COLLECTOR_CTX.reset(token)
