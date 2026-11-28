"""Configuración de la app, leída desde variables de entorno y el archivo .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google / Gemini
    gemini_api_key: str = ""
    google_cloud_project: str = ""
    file_search_store_id: str = ""

    # Base de datos local (SQLite)
    database_path: str = "argos.db"

    # TODO: agregar aquí el resto de settings que vayan apareciendo
    #       (modelo de Gemini a usar, rutas de los CSV del MTPE, etc.)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
