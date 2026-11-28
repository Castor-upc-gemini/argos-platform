"""Inicialización de la base de datos SQLite local."""

import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import settings


def init_db(db_path: str | None = None) -> Path:
    """Crea el archivo SQLite si no existe y devuelve su ruta.

    Se llama al arrancar la app (ver lifespan en app/main.py).
    """
    path = Path(db_path or settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)):
        # TODO: crear las tablas cuando se definan los modelos
        pass
    return path
