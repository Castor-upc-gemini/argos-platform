"""Configuracion de la app, leida desde variables de entorno y el archivo .env.

Los nombres de las variables son los de la seccion 5 del plan maestro. Los nombres
de modelo NUNCA van en el codigo: siempre por variable de entorno.
"""

from functools import lru_cache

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


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
