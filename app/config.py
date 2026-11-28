"""Configuración de la app, leída desde variables de entorno y el archivo .env."""

from functools import lru_cache
import os

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google / Gemini
    gemini_api_key: str = ""
    gemini_flash_model: str = ""
    gemini_live_model: str = ""
    google_cloud_project: str = ""
    file_search_store_id: str = ""

    # Seguridad entre app y backend / modo mock
    argos_api_key: str = ""
    argos_mock: bool = False

    # Modelos de respaldo si el principal está saturado (coma separada)
    gemini_flash_fallback_models: str = "gemini-3-flash-preview,gemini-flash-lite-latest"

    # Base de datos local (SQLite)
    database_path: str = "argos.db"

    @field_validator("argos_mock", mode="before")
    @classmethod
    def _empty_str_to_false(cls, v: object) -> object:
        if v == "":
            return False
        return v


def get_argos_api_key() -> str:
    if "ARGOS_API_KEY" in os.environ:
        return os.environ["ARGOS_API_KEY"]
    return settings.argos_api_key


def is_argos_mock() -> bool:
    if "ARGOS_MOCK" in os.environ:
        return os.environ["ARGOS_MOCK"].strip().lower() in {"1", "true", "yes"}
    return bool(settings.argos_mock)


def get_gemini_flash_model() -> str:
    if "GEMINI_FLASH_MODEL" in os.environ and os.environ["GEMINI_FLASH_MODEL"].strip():
        return os.environ["GEMINI_FLASH_MODEL"].strip()
    return settings.gemini_flash_model.strip()


def get_gemini_live_model() -> str:
    if "GEMINI_LIVE_MODEL" in os.environ and os.environ["GEMINI_LIVE_MODEL"].strip():
        return os.environ["GEMINI_LIVE_MODEL"].strip()
    return settings.gemini_live_model.strip()


def get_gemini_flash_models() -> list[str]:
    """Modelo Flash principal seguido de los de respaldo, sin repetidos ni vacíos.

    La disponibilidad de los modelos de Gemini cambia hora a hora (un id puede devolver
    `503 UNAVAILABLE` por alta demanda o `404` si fue retirado). El diagnóstico recorre
    esta lista en orden y solo falla si todos están saturados.
    """
    candidatos = [get_gemini_flash_model()]

    crudos = os.environ.get(
        "GEMINI_FLASH_FALLBACK_MODELS",
        settings.gemini_flash_fallback_models,
    )
    candidatos.extend(parte.strip() for parte in crudos.split(","))

    vistos: set[str] = set()
    modelos: list[str] = []
    for modelo in candidatos:
        if modelo and modelo not in vistos:
            vistos.add(modelo)
            modelos.append(modelo)
    return modelos


def get_database_path() -> str:
    if "DATABASE_PATH" in os.environ and os.environ["DATABASE_PATH"].strip():
        return os.environ["DATABASE_PATH"].strip()
    return settings.database_path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
