"""SQLite local: esquema de sesiones, pasos y alertas (plan secciones 7.2 y 7.3).

Las tablas se crean con IF NOT EXISTS porque este mismo archivo lo comparte la
tabla de maestros (T24), que vive en la rama de otro dev. Nadie pisa a nadie.

Las marcas de tiempo se guardan en ISO 8601 con el huso de Lima (UTC-5). Peru no
tiene horario de verano, asi que el desfase es fijo y no hace falta zoneinfo.
"""

from __future__ import annotations

import os
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import settings

LIMA = timezone(timedelta(hours=-5))

# Crockford base32, el alfabeto de ULID: sin I, L, O ni U para no confundir al leer.
_ALFABETO = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS sesiones (
    id            TEXT PRIMARY KEY,
    perfil        TEXT NOT NULL,
    fuente_camara TEXT,
    tarea         TEXT,
    creada_en     TEXT NOT NULL,
    cerrada_en    TEXT,
    resumen       TEXT,
    maestro_id    TEXT
);

CREATE TABLE IF NOT EXISTS pasos (
    id           TEXT PRIMARY KEY,
    sesion_id    TEXT NOT NULL REFERENCES sesiones(id) ON DELETE CASCADE,
    numero       INTEGER NOT NULL,
    descripcion  TEXT NOT NULL,
    norma_codigo TEXT,
    ts           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alertas (
    id        TEXT PRIMARY KEY,
    sesion_id TEXT NOT NULL REFERENCES sesiones(id) ON DELETE CASCADE,
    nivel     TEXT NOT NULL,
    motivo    TEXT NOT NULL,
    origen    TEXT NOT NULL,
    ts        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pasos_sesion   ON pasos(sesion_id, numero);
CREATE INDEX IF NOT EXISTS idx_alertas_sesion ON alertas(sesion_id, ts);
"""


def ahora_iso() -> str:
    """Marca de tiempo ISO 8601 con el huso de Lima, como la usa el plan."""
    return datetime.now(LIMA).isoformat(timespec="seconds")


def nuevo_id(prefijo: str) -> str:
    """Identificador tipo ULID: `ses_01J...`, ordenable por tiempo.

    Los primeros 10 caracteres son el milisegundo actual, asi que ordenar por id
    es ordenar por fecha de creacion. Los 16 siguientes son aleatorios.
    """
    ms = int(time.time() * 1000)
    tiempo = "".join(_ALFABETO[(ms >> turno) & 0x1F] for turno in range(45, -1, -5))
    azar = "".join(secrets.choice(_ALFABETO) for _ in range(16))
    return f"{prefijo}_{tiempo}{azar}"


def ruta_db(db_path: str | None = None) -> Path:
    return Path(db_path or settings.database_path)


def init_db(db_path: str | None = None) -> Path:
    """Crea el archivo SQLite y las tablas si faltan. Lo llama el lifespan de main.py."""
    path = ruta_db(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con:
        con.executescript(ESQUEMA)
        _migrar(con)
        con.commit()
    return path


def _migrar(con: sqlite3.Connection) -> None:
    """Agrega a un argos.db viejo las columnas que el esquema gano despues.

    CREATE TABLE IF NOT EXISTS no toca una tabla que ya existe, asi que sin esto
    un SQLite creado antes de T36 se quedaria sin sesiones.maestro_id.
    """
    columnas = {fila[1] for fila in con.execute("PRAGMA table_info(sesiones)")}
    if "maestro_id" not in columnas:
        con.execute("ALTER TABLE sesiones ADD COLUMN maestro_id TEXT")
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_sesiones_maestro ON sesiones(maestro_id, cerrada_en)"
    )


@contextmanager
def conexion(db_path: str | None = None):
    """Conexion con filas accesibles por nombre y claves foraneas activadas."""
    con = sqlite3.connect(ruta_db(db_path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()
