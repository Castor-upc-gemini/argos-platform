"""Configuracion de la app, leida desde variables de entorno y el archivo .env.

Los nombres de las variables son los de la seccion 5 del plan maestro. Los nombres
de modelo NUNCA van en el codigo: siempre por variable de entorno.

Las funciones `get_*` leen primero `os.environ` y solo despues el objeto `settings`,
que pydantic-settings cachea al importar el modulo. Hacen falta porque los tests y el
paquete de despliegue cambian variables de entorno ya iniciado el proceso.
"""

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

    # --- Gemini ---
    gemini_api_key: str = ""
    # Modelo Flash multimodal: lo usan el vigia y el diagnostico.
    gemini_flash_model: str = ""
    # Modelos de respaldo si el principal esta saturado (coma separada).
    gemini_flash_fallback_models: str = "gemini-3-flash-preview,gemini-flash-lite-latest"
    # Modelo Live: el backend se lo entrega a la app en POST /v1/sesiones.
    gemini_live_model: str = ""
    # Modelo que ejecuta la busqueda del RAG. Se separa del Flash general porque
    # la latencia manda: ver docs/normas_verificadas.md. Vacio = usa el Flash.
    gemini_rag_model: str = ""
    # Id del File Search store con las normas RNE (lo crea app/rag/ingest_normas.py).
    file_search_store: str = ""

    # --- Contrato con la app ---
    # Clave compartida simple: la app la manda en el header X-Argos-Key.
    argos_api_key: str = ""
    # ARGOS_MOCK=1 -> las respuestas salen de fixtures/ y no se llama a Gemini.
    argos_mock: bool = False

    # --- Datos locales ---
    database_path: str = "argos.db"
    # Rutas de los datos crudos (ver data/README.md). No se versionan.
    mtpe_accidentes_csv: str = "data/mtpe/accidentesTrabajoMortales/Dataset__Noti_AT_Mort_SAT_0.csv"
    mtpe_enfermedades_csv: str = "data/mtpe/enfermedadesOcupacionales/Dataset__Noti_Enfer_Ocup_SAT_0.csv"
    rne_pdf_dir: str = "data/rne"

    # --- Solo para P2 (Agent Engine / Gemini Enterprise) ---
    google_cloud_project: str = ""

    @field_validator("argos_mock", mode="before")
    @classmethod
    def _empty_str_to_false(cls, v: object) -> object:
        # ARGOS_MOCK= (vacio en el .env) no debe reventar la validacion.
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
    """Modelo Flash principal seguido de los de respaldo, sin repetidos ni vacios.

    La disponibilidad de los modelos de Gemini cambia hora a hora (un id puede devolver
    `503 UNAVAILABLE` por alta demanda o `404` si fue retirado). El diagnostico recorre
    esta lista en orden y solo falla si todos estan saturados.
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
