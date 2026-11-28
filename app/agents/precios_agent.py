"""Sub-agente ADK de precios con Google Search grounding y fallback demo (T18, T21)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import time
import unicodedata
import uuid

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.adk.tools import AgentTool, google_search
from google.genai import types

from app.agents.reintentos import (
    codigo_saturacion_gemini,
    config_generacion_sin_reintentos,
)
from app.config import get_gemini_flash_model
from app.schemas.diagnostico import (
    MaterialPresupuesto,
    MaterialRequeridoAgente,
    PreciosCotizados,
    PresupuestoDiagnostico,
)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"
NOTA_GROUNDING = "Precios referenciales con fuente"
NOTA_FALLBACK = "Precio de ejemplo"
SALTO = chr(10)

logger = logging.getLogger(__name__)

# Cortocircuito de cuota: tras un 429 de Google Search grounding no vale la pena reintentar
# en cada diagnóstico, porque la cuota es por clave y tarda en reponerse. Durante el
# enfriamiento se va directo al fallback determinista de T21.
COOLDOWN_GROUNDING_S = 600.0
_GROUNDING_BLOQUEADO_HASTA = 0.0


def _grounding_en_cooldown() -> bool:
    return time.monotonic() < _GROUNDING_BLOQUEADO_HASTA


def _marcar_grounding_sin_cuota() -> None:
    global _GROUNDING_BLOQUEADO_HASTA
    _GROUNDING_BLOQUEADO_HASTA = time.monotonic() + COOLDOWN_GROUNDING_S


def reiniciar_cooldown_grounding() -> None:
    """Reinicia el cortocircuito (uso en tests y al reintentar a mano tras reponer cuota)."""
    global _GROUNDING_BLOQUEADO_HASTA
    _GROUNDING_BLOQUEADO_HASTA = 0.0


def _normalizar_texto(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip()


def cargar_catalogo_precios_demo() -> dict:
    ruta = FIXTURES_DIR / "precios_demo.json"
    return json.loads(ruta.read_text(encoding="utf-8"))


def buscar_precio_demo(nombre: str) -> tuple[int | float, int | float]:
    """Busca un rango unitario en fixtures/precios_demo.json sin inventar URLs."""
    catalogo = cargar_catalogo_precios_demo()
    nombre_norm = _normalizar_texto(nombre)

    for item in catalogo.get("items", []):
        for kw in item.get("keywords", []):
            if _normalizar_texto(kw) in nombre_norm:
                return item["precio_min"], item["precio_max"]

    por_defecto = catalogo.get("default", {"precio_min": 10, "precio_max": 25})
    return por_defecto["precio_min"], por_defecto["precio_max"]


def calcular_presupuesto(
    materiales: list[MaterialPresupuesto],
    nota: str,
) -> PresupuestoDiagnostico:
    """Calcula el presupuesto total en código como suma de precio * cantidad (solo materiales)."""
    total_min = round(sum(float(m.precio_min) * float(m.cantidad) for m in materiales), 2)
    total_max = round(sum(float(m.precio_max) * float(m.cantidad) for m in materiales), 2)

    min_val: int | float = int(total_min) if total_min.is_integer() else total_min
    max_val: int | float = int(total_max) if total_max.is_integer() else total_max
    return PresupuestoDiagnostico(
        min=min_val,
        max=max_val,
        moneda="PEN",
        nota=nota,
    )


def construir_materiales_fallback(
    requeridos: list[MaterialRequeridoAgente],
) -> tuple[list[MaterialPresupuesto], PresupuestoDiagnostico]:
    """Construye materiales y presupuesto desde fixtures/precios_demo.json (T21)."""
    materiales: list[MaterialPresupuesto] = []
    for req in requeridos:
        p_min, p_max = buscar_precio_demo(req.nombre)
        materiales.append(
            MaterialPresupuesto(
                nombre=req.nombre,
                cantidad=req.cantidad,
                unidad=req.unidad,
                precio_min=p_min,
                precio_max=p_max,
                fuente_url=None,
            )
        )
    presupuesto = calcular_presupuesto(materiales, nota=NOTA_FALLBACK)
    return materiales, presupuesto


def extraer_urls_grounding(grounding_metadata: object) -> list[str]:
    """Extrae URLs reales únicamente desde los metadatos de Search grounding."""
    if grounding_metadata is None:
        return []

    chunks = None
    if isinstance(grounding_metadata, dict):
        chunks = grounding_metadata.get("grounding_chunks") or grounding_metadata.get(
            "groundingChunks"
        )
    else:
        chunks = getattr(grounding_metadata, "grounding_chunks", None)

    if not chunks:
        return []

    urls: list[str] = []
    for chunk in chunks:
        web = chunk.get("web") if isinstance(chunk, dict) else getattr(chunk, "web", None)
        if web is None:
            continue
        uri = web.get("uri") if isinstance(web, dict) else getattr(web, "uri", None)
        if isinstance(uri, str) and uri.startswith(("http://", "https://")) and uri not in urls:
            urls.append(uri)
    return urls


def _extraer_json_objeto(texto: str) -> dict | list | None:
    limpio = texto.strip()
    bloque = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", limpio, flags=re.DOTALL)
    candidato = bloque.group(1) if bloque else limpio
    if not bloque:
        inicio_obj = limpio.find("{")
        fin_obj = limpio.rfind("}")
        if inicio_obj != -1 and fin_obj > inicio_obj:
            candidato = limpio[inicio_obj : fin_obj + 1]
    try:
        return json.loads(candidato)
    except json.JSONDecodeError:
        return None


def construir_consulta_natural(requeridos: list[MaterialRequeridoAgente]) -> str:
    """Arma la pregunta de precios en lenguaje natural para el paso fundamentado.

    Medido el 28 nov 2026: si el prompt exige un bloque JSON, Gemini busca pero devuelve
    `grounding_chunks` vacío (solo `search_entry_point`), así que el presupuesto se quedaba
    sin `fuente_url`. Preguntando en prosa devuelve 3 fuentes reales. La estructura se saca
    después con `extraer_precios_estructurados`.
    """
    items = ", ".join(f"{r.nombre} (por {r.unidad})" for r in requeridos)
    return (
        "¿Cuánto cuesta en soles peruanos (PEN) cada uno de estos materiales en ferreterías "
        f"de Perú como Sodimac, Promart o Maestro? {items}. "
        "Indica el rango de precio por unidad de cada uno y en qué comercio lo viste."
    )


def construir_consulta_corta(requeridos: list[MaterialRequeridoAgente]) -> str:
    """Pregunta más corta para el segundo intento del paso 1.

    Cuanto más directa es la pregunta, más fiable es que Gemini adjunte `grounding_chunks`.
    """
    items = ", ".join(r.nombre for r in requeridos)
    return f"¿Cuánto cuesta {items} en soles en ferreterías de Perú?"


def build_precios_extractor_agent(model_name: str | None = None) -> LlmAgent:
    """Agente del paso 2: convierte el informe fundamentado en precios estructurados.

    No lleva `google_search`: su única tarea es leer los números del informe del paso 1,
    así que no necesita (ni debe) volver a buscar.
    """
    modelo = (model_name or get_gemini_flash_model()).strip()
    if not modelo:
        raise ValueError("GEMINI_FLASH_MODEL no está configurado.")

    prompt = (PROMPTS_DIR / "precios_extractor_system.txt").read_text(encoding="utf-8")
    return LlmAgent(
        name="precios_extractor_agent",
        description="Extrae los rangos de precio en PEN desde el informe de precios en prosa.",
        model=modelo,
        instruction=prompt,
        output_schema=PreciosCotizados,
        generate_content_config=config_generacion_sin_reintentos(),
    )


async def extraer_precios_estructurados(
    informe: str,
    requeridos: list[MaterialRequeridoAgente],
    model_name: str | None = None,
) -> list[dict]:
    """Ejecuta el paso 2 y devuelve los materiales cotizados como lista de dicts."""
    agent = build_precios_extractor_agent(model_name=model_name)
    runner = InMemoryRunner(agent=agent, app_name="argos_precios_extractor")
    session_id = f"ext_{uuid.uuid4().hex[:12]}"
    user_id = "argos_backend"
    await runner.session_service.create_session(
        app_name="argos_precios_extractor",
        user_id=user_id,
        session_id=session_id,
    )

    pedido = json.dumps(
        [{"nombre": r.nombre, "unidad": r.unidad} for r in requeridos], ensure_ascii=False
    )
    mensaje = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text=(
                    "Materiales pedidos: "
                    + pedido
                    + SALTO
                    + "Informe de precios:"
                    + SALTO
                    + informe
                )
            )
        ],
    )

    textos: list[str] = []
    try:
        async for event in runner.run_async(
            user_id=user_id, session_id=session_id, new_message=mensaje
        ):
            if getattr(event, "output", None) is not None:
                if isinstance(event.output, PreciosCotizados):
                    return [m.model_dump() for m in event.output.materiales]
                if isinstance(event.output, dict):
                    return [
                        m
                        for m in event.output.get("materiales", [])
                        if isinstance(m, dict)
                    ]
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "text", None) and not getattr(part, "thought", False):
                        textos.append(part.text)
    finally:
        await runner.close()

    parsed = _extraer_json_objeto(SALTO.join(textos))
    if isinstance(parsed, dict) and isinstance(parsed.get("materiales"), list):
        return [m for m in parsed["materiales"] if isinstance(m, dict)]
    if isinstance(parsed, list):
        return [m for m in parsed if isinstance(m, dict)]
    return []


def build_precios_agent(model_name: str | None = None) -> LlmAgent:
    """Construye el LlmAgent de precios con google_search como única tool (T18)."""
    modelo = (model_name or get_gemini_flash_model()).strip()
    if not modelo:
        raise ValueError("GEMINI_FLASH_MODEL no está configurado.")

    prompt = (PROMPTS_DIR / "precios_system.txt").read_text(encoding="utf-8")
    return LlmAgent(
        name="precios_agent",
        description=(
            "Busca precios referenciales unitarios en soles (PEN) en comercios de Perú "
            "para una lista de materiales de obra usando Google Search."
        ),
        model=modelo,
        instruction=prompt,
        tools=[google_search],
        generate_content_config=config_generacion_sin_reintentos(),
    )


def build_precios_agent_tool(model_name: str | None = None) -> AgentTool:
    """Envuelve el sub-agente de precios como AgentTool propagando grounding_metadata (Plan §5)."""
    return AgentTool(
        agent=build_precios_agent(model_name=model_name),
        propagate_grounding_metadata=True,
    )


async def cotizar_materiales_con_grounding(
    requeridos: list[MaterialRequeridoAgente],
    model_name: str | None = None,
) -> tuple[list[MaterialPresupuesto], PresupuestoDiagnostico]:
    """Ejecuta precios_agent para obtener precios y fuente_url de grounding, o usa fallback."""
    if not requeridos:
        return [], PresupuestoDiagnostico(min=0, max=0, moneda="PEN", nota=NOTA_FALLBACK)

    if _grounding_en_cooldown():
        logger.warning(
            "Google Search grounding sin cuota (429 reciente); se usa fallback demo sin consultar."
        )
        return construir_materiales_fallback(requeridos)

    try:
        agent = build_precios_agent(model_name=model_name)

        async def _consultar(consulta: str) -> tuple[list[str], list[str]]:
            """Un turno del paso 1: devuelve (textos, urls de grounding)."""
            runner = InMemoryRunner(agent=agent, app_name="argos_precios")
            session_id = f"pre_{uuid.uuid4().hex[:12]}"
            user_id = "argos_backend"
            await runner.session_service.create_session(
                app_name="argos_precios",
                user_id=user_id,
                session_id=session_id,
            )
            mensaje = types.Content(
                role="user", parts=[types.Part.from_text(text=consulta)]
            )

            textos_turno: list[str] = []
            urls_turno: list[str] = []
            try:
                async for event in runner.run_async(
                    user_id=user_id,
                    session_id=session_id,
                    new_message=mensaje,
                ):
                    if getattr(event, "grounding_metadata", None) is not None:
                        for u in extraer_urls_grounding(event.grounding_metadata):
                            if u not in urls_turno:
                                urls_turno.append(u)
                    if event.content and event.content.parts:
                        for part in event.content.parts:
                            if getattr(part, "text", None) and not getattr(
                                part, "thought", False
                            ):
                                textos_turno.append(part.text)
            finally:
                await runner.close()
            return textos_turno, urls_turno

        textos, urls_grounding = await _consultar(construir_consulta_natural(requeridos))

        if not urls_grounding:
            # Gemini a veces busca y devuelve `grounding_chunks` vacío (solo
            # `search_entry_point`). Un segundo intento con la pregunta corta suele traer
            # las fuentes; si tampoco, manda el fallback de T21.
            logger.warning(
                "precios_agent sin grounding_chunks; segundo intento con consulta corta."
            )
            textos_retry, urls_grounding = await _consultar(
                construir_consulta_corta(requeridos)
            )
            if textos_retry:
                textos = textos_retry

        if not urls_grounding:
            logger.warning("precios_agent sin grounding_metadata; se usa fallback demo.")
            return construir_materiales_fallback(requeridos)

        informe = SALTO.join(textos)
        parsed = _extraer_json_objeto(informe)
        items_cotizados: list[dict] = []
        if isinstance(parsed, dict) and isinstance(parsed.get("materiales"), list):
            items_cotizados = [x for x in parsed["materiales"] if isinstance(x, dict)]
        elif isinstance(parsed, list):
            items_cotizados = [x for x in parsed if isinstance(x, dict)]

        if not items_cotizados and informe.strip():
            # Camino normal: el paso 1 responde en prosa para no perder el grounding, así que
            # los números se estructuran en un segundo turno sin búsqueda (T18).
            items_cotizados = await extraer_precios_estructurados(
                informe, requeridos, model_name=model_name
            )

        if not items_cotizados:
            logger.warning("precios_agent no devolvió precios utilizables; se usa fallback demo.")
            return construir_materiales_fallback(requeridos)

        fuente_principal = urls_grounding[0]
        materiales_salida: list[MaterialPresupuesto] = []
        usaron_fallback_alguno = False

        for idx, req in enumerate(requeridos):
            req_norm = _normalizar_texto(req.nombre)
            elegido = next(
                (
                    it
                    for it in items_cotizados
                    if _normalizar_texto(str(it.get("nombre", ""))) in req_norm
                    or req_norm in _normalizar_texto(str(it.get("nombre", "")))
                ),
                items_cotizados[idx] if idx < len(items_cotizados) else None,
            )

            p_min = elegido.get("precio_min") if isinstance(elegido, dict) else None
            p_max = elegido.get("precio_max") if isinstance(elegido, dict) else None
            if (
                isinstance(p_min, (int, float))
                and isinstance(p_max, (int, float))
                and p_min > 0
                and p_max >= p_min
            ):
                url_item = urls_grounding[min(idx, len(urls_grounding) - 1)] or fuente_principal
                materiales_salida.append(
                    MaterialPresupuesto(
                        nombre=req.nombre,
                        cantidad=req.cantidad,
                        unidad=req.unidad,
                        precio_min=p_min,
                        precio_max=p_max,
                        fuente_url=url_item,
                    )
                )
            else:
                usaron_fallback_alguno = True
                fb_min, fb_max = buscar_precio_demo(req.nombre)
                materiales_salida.append(
                    MaterialPresupuesto(
                        nombre=req.nombre,
                        cantidad=req.cantidad,
                        unidad=req.unidad,
                        precio_min=fb_min,
                        precio_max=fb_max,
                        fuente_url=None,
                    )
                )

        nota = NOTA_FALLBACK if usaron_fallback_alguno else NOTA_GROUNDING
        return materiales_salida, calcular_presupuesto(materiales_salida, nota=nota)
    except Exception as exc:
        # Ante 429/503 u otro fallo se mantiene la regla T21: precios de ejemplo sin URL.
        # Se registra la causa para no ocultarla.
        if codigo_saturacion_gemini(exc) == 429:
            _marcar_grounding_sin_cuota()
            logger.warning(
                "precios_agent sin cuota de grounding (429); fallback demo y cortocircuito %.0f s.",
                COOLDOWN_GROUNDING_S,
            )
        else:
            logger.warning(
                "precios_agent falló (%s: %s); se usa fallback demo.", type(exc).__name__, exc
            )
        return construir_materiales_fallback(requeridos)
