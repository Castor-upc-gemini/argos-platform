"""SQLite local: tabla de maestros ficticios de demostracion (plan seccion 7.6).

Separado de `app/data/db.py` (sesiones, pasos y alertas) a proposito: son dos conjuntos
de tablas independientes sobre el mismo archivo, y cada init es idempotente, asi que el
orden en que se llamen no importa.
"""

import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import get_database_path

MAESTROS_DEMO_SEED: tuple[tuple[str, str, str, str, float, str, int], ...] = (
    (
        "mae_demo_elec_01",
        "Carlos M. (Dato de ejemplo)",
        "Instalador electricista",
        "electricidad",
        1.2,
        "+51 900 000 101",
        1,
    ),
    (
        "mae_demo_elec_02",
        "Rosa P. (Dato de ejemplo)",
        "Técnica electricista de interiores",
        "electricidad",
        2.5,
        "+51 900 000 102",
        1,
    ),
    (
        "mae_demo_gas_01",
        "Jorge L. (Dato de ejemplo)",
        "Maestro gasfitero e instalaciones sanitarias",
        "gasfiteria",
        1.4,
        "+51 900 000 201",
        1,
    ),
    (
        "mae_demo_gas_02",
        "Elena V. (Dato de ejemplo)",
        "Especialista en redes sanitarias y gas",
        "gasfiteria",
        3.1,
        "+51 900 000 202",
        1,
    ),
    (
        "mae_demo_alb_01",
        "Miguel A. (Dato de ejemplo)",
        "Maestro albañil y estructuras",
        "albanileria",
        1.8,
        "+51 900 000 301",
        1,
    ),
)


def init_maestros(db_path: str | None = None) -> Path:
    """Crea el archivo SQLite, la tabla de maestros de demostración y su semilla ficticia."""
    path = Path(db_path or get_database_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS maestros (
                    id TEXT PRIMARY KEY,
                    nombre TEXT NOT NULL,
                    oficio TEXT NOT NULL,
                    categoria TEXT NOT NULL,
                    distancia_km REAL NOT NULL,
                    telefono TEXT NOT NULL,
                    es_ficticio INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            conn.executemany(
                """
                INSERT OR IGNORE INTO maestros (
                    id, nombre, oficio, categoria, distancia_km, telefono, es_ficticio
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                MAESTROS_DEMO_SEED,
            )
    return path


def listar_maestros_demo(
    categoria: str | None = None,
    db_path: str | None = None,
) -> list[dict[str, object]]:
    """Consulta los maestros ficticios de demostración en SQLite."""
    path = init_maestros(db_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        if categoria:
            rows = conn.execute(
                """
                SELECT id, nombre, oficio, distancia_km, telefono
                FROM maestros
                WHERE categoria = ?
                ORDER BY distancia_km ASC
                """,
                (categoria,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, nombre, oficio, distancia_km, telefono
                FROM maestros
                ORDER BY distancia_km ASC
                """
            ).fetchall()

    return [
        {
            "id": str(r["id"]),
            "nombre": str(r["nombre"]),
            "oficio": str(r["oficio"]),
            "distancia_km": float(r["distancia_km"]),
            "telefono": str(r["telefono"]),
            "es_ficticio": True,
        }
        for r in rows
    ]
