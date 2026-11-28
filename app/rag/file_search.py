"""RAG sobre las normas del RNE con File Search (T29, plan seccion 7.3).

Lo expone POST /v1/tools/consultar_norma.

Regla dura del plan: el `pasaje` sale LITERAL de los fragmentos recuperados
(`grounding_chunks[].retrieved_context.text`), nunca de la redaccion del modelo.
El texto que genera el modelo se descarta a proposito: solo se usa para que el
servicio ejecute la busqueda. Si no hay fragmentos, `encontrado=false` y la IA
debe decir que no encontro la norma en vez de inventarla (regla 8).

El codigo, el titulo y la fuente de cada resultado salen de la tabla NORMAS de
app/rag/ingest_normas.py, no de lo que diga el modelo.
"""

from __future__ import annotations

import time

from google import genai
from google.genai import types

from app.config import settings
from app.rag.ingest_normas import NORMAS, codigo_de_nombre

TOP_K = 5

# El modelo redacta una respuesta que NO se usa: solo sirve para que el servicio
# ejecute la busqueda. Se le pide que sea breve y se le apaga el razonamiento,
# porque con thinking la misma consulta pasa de ~4,6 s a ~17 s.
INSTRUCCION = (
    "Busca SIEMPRE en las normas antes de responder. "
    "Responde en una sola frase breve."
)
MAX_TOKENS_RESPUESTA = 200


class StoreNoConfigurado(RuntimeError):
    """Falta FILE_SEARCH_STORE en el .env. Correr `py -m app.rag.ingest_normas`."""


def _cliente() -> genai.Client:
    if not settings.gemini_api_key:
        raise StoreNoConfigurado("Falta GEMINI_API_KEY en el .env")
    if not settings.file_search_store:
        raise StoreNoConfigurado(
            "Falta FILE_SEARCH_STORE en el .env. "
            "Correr `py -m app.rag.ingest_normas` y copiar el id que imprime."
        )
    return genai.Client(api_key=settings.gemini_api_key)


def _datos_de(documento: str) -> dict[str, str]:
    """Codigo, titulo y fuente reales a partir del nombre del PDF."""
    codigo = codigo_de_nombre(documento)
    if codigo and codigo in NORMAS:
        return NORMAS[codigo]
    return {"codigo": "", "titulo": "", "fuente": "Reglamento Nacional de Edificaciones"}


def consultar_norma(consulta: str, codigo_norma: str | None = None) -> dict:
    """Busca en el RNE el pasaje que responde a la consulta.

    Args:
        consulta: Que se necesita saber, en lenguaje natural.
        codigo_norma: Opcional, para acotar: "EM.010" | "IS.010" | "E.070".

    Returns:
        El contrato de la seccion 7.3: encontrado, resultados[] con
        codigo/titulo/pasaje/fuente/documento, y latencia_ms.

    Raises:
        StoreNoConfigurado: si falta la clave o el id del store.
    """
    cliente = _cliente()
    inicio = time.monotonic()

    file_search = types.FileSearch(
        file_search_store_names=[settings.file_search_store],
        top_k=TOP_K,
    )
    if codigo_norma:
        # El metadato `codigo` se adjunta al subir cada PDF en ingest_normas.
        esperado = NORMAS.get(codigo_norma.upper(), {}).get("codigo")
        if esperado:
            file_search.metadata_filter = f'codigo="{esperado}"'

    respuesta = cliente.models.generate_content(
        model=settings.gemini_rag_model or settings.gemini_flash_model,
        contents=consulta,
        config=types.GenerateContentConfig(
            tools=[types.Tool(file_search=file_search)],
            system_instruction=INSTRUCCION,
            max_output_tokens=MAX_TOKENS_RESPUESTA,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    latencia_ms = int((time.monotonic() - inicio) * 1000)

    candidatos = respuesta.candidates or []
    metadata = candidatos[0].grounding_metadata if candidatos else None
    fragmentos = (metadata.grounding_chunks or []) if metadata else []

    resultados: list[dict] = []
    vistos: set[str] = set()
    for fragmento in fragmentos:
        contexto = getattr(fragmento, "retrieved_context", None)
        if contexto is None:
            continue
        pasaje = (contexto.text or "").strip()
        if not pasaje or pasaje in vistos:
            continue
        vistos.add(pasaje)
        documento = contexto.title or contexto.document_name or ""
        datos = _datos_de(documento)
        resultados.append(
            {
                "codigo": datos["codigo"],
                "titulo": datos["titulo"],
                "pasaje": pasaje,
                "fuente": datos["fuente"],
                "documento": documento,
            }
        )

    return {
        "encontrado": bool(resultados),
        "resultados": resultados,
        "latencia_ms": latencia_ms,
    }
