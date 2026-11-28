"""Política de reintentos ante saturación de Gemini (429 / 503) compartida por los agentes ADK."""

from __future__ import annotations

from google.genai import errors as genai_errors
from google.genai import types

MAX_REINTENTOS = 2  # reintentos adicionales al intento inicial
CODIGOS_REINTENTABLES = (429, 503)


def opciones_reintento() -> types.HttpRetryOptions:
    """1 intento + máximo 2 reintentos, solo para 429/503, con backoff corto (~1 s, ~2 s)."""
    return types.HttpRetryOptions(
        attempts=1 + MAX_REINTENTOS,
        initial_delay=1.0,
        max_delay=4.0,
        exp_base=2.0,
        jitter=0.5,
        http_status_codes=list(CODIGOS_REINTENTABLES),
    )


def config_generacion_con_reintentos() -> types.GenerateContentConfig:
    """GenerateContentConfig con reintentos por request (respetado por google-genai)."""
    return types.GenerateContentConfig(
        http_options=types.HttpOptions(retry_options=opciones_reintento()),
    )


def config_generacion_sin_reintentos() -> types.GenerateContentConfig:
    """GenerateContentConfig de un solo intento, para el sub-agente de precios.

    El presupuesto tiene un fallback determinista inmediato (T21), así que reintentar un
    429 de cuota solo suma minutos de backoff a la latencia del diagnóstico sin cambiar el
    resultado. Medido el 28 nov 2026: hasta 265 s por diagnóstico con reintentos.
    """
    return types.GenerateContentConfig(
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def codigo_saturacion_gemini(exc: BaseException | None) -> int | None:
    """Devuelve 429 o 503 si la cadena de excepciones contiene ese error de la API de Gemini.

    ADK envuelve los errores del modelo (p. ej. en `DynamicNodeFailError`), por eso se
    recorre `__cause__` / `__context__` hasta encontrar el `APIError` original.
    """
    vistos: set[int] = set()
    actual = exc
    while actual is not None and id(actual) not in vistos:
        vistos.add(id(actual))
        if isinstance(actual, genai_errors.APIError) and actual.code in CODIGOS_REINTENTABLES:
            return int(actual.code)
        actual = actual.__cause__ or actual.__context__
    return None
