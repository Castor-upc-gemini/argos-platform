"""Pasaporte del Maestro sobre las sesiones guardadas (T36, plan seccion 7.6).

Lee las mismas tablas que llena el Modo en Vivo (sesiones, pasos, alertas) y la
tabla de maestros ficticios de T24. No llama a ningun modelo: el pasaporte tiene
que abrir aunque no haya red ni cuota.
"""

from __future__ import annotations

from app.data.db import conexion, ruta_db
from app.data.maestros import init_maestros

# Maestro al que se le anotan las sesiones de la demo. Es el primero de la
# semilla de T24 (Carlos M., instalador electricista), el mismo que muestra el
# mock de la app.
MAESTRO_DEMO_ID = "mae_demo_elec_01"

# La pantalla del Pasaporte de la app pide /pasaporte/mae_demo por defecto
# (lib/features/pasaporte/pasaporte_screen.dart). Se acepta como alias para que
# funcione sin recompilar la app.
ALIAS = {"mae_demo": MAESTRO_DEMO_ID}

ETIQUETA = "Portafolio de preparación para certificación MTPE"
AVISO = (
    "No es evidencia oficial. La certificación de competencias laborales la "
    "otorgan únicamente los centros autorizados por el MTPE."
)


def resolver_maestro_id(maestro_id: str) -> str:
    return ALIAS.get(maestro_id, maestro_id)


def maestro_de_la_sesion(perfil: str, maestro_id: str | None) -> str | None:
    """A que maestro se le anota una sesion nueva.

    Una sesion del perfil "hogar" no es un trabajo de oficio, asi que no entra en
    ningun pasaporte salvo que la app diga explicitamente de quien es.
    """
    if maestro_id:
        return resolver_maestro_id(maestro_id.strip())
    if perfil == "maestro":
        return MAESTRO_DEMO_ID
    return None


def armar_pasaporte(maestro_id: str) -> dict | None:
    """Devuelve el pasaporte del maestro, o None si el maestro no existe."""
    maestro_id = resolver_maestro_id(maestro_id)
    # La tabla de maestros vive en el mismo SQLite; init es idempotente y
    # garantiza que exista aunque el lifespan no haya corrido (tests, scripts).
    init_maestros(str(ruta_db()))

    with conexion() as con:
        maestro = con.execute(
            "SELECT id, nombre, oficio, es_ficticio FROM maestros WHERE id = ?",
            (maestro_id,),
        ).fetchone()
        if maestro is None:
            return None

        # Solo cuentan las sesiones cerradas: una sesion abierta es un trabajo
        # que todavia no termino. Las mas recientes primero.
        sesiones = con.execute(
            "SELECT id, tarea, resumen, cerrada_en FROM sesiones"
            " WHERE maestro_id = ? AND cerrada_en IS NOT NULL"
            " ORDER BY cerrada_en DESC, id DESC",
            (maestro_id,),
        ).fetchall()

        trabajos = []
        for s in sesiones:
            normas: list[str] = []
            for (codigo,) in con.execute(
                "SELECT norma_codigo FROM pasos"
                " WHERE sesion_id = ? AND norma_codigo IS NOT NULL ORDER BY numero",
                (s["id"],),
            ):
                if codigo not in normas:
                    normas.append(codigo)
            (alertas,) = con.execute(
                "SELECT COUNT(*) FROM alertas WHERE sesion_id = ?", (s["id"],)
            ).fetchone()
            trabajos.append(
                {
                    "sesion_id": s["id"],
                    "titulo": _titulo(s["tarea"], s["resumen"]),
                    "fecha": s["cerrada_en"],
                    "normas": normas,
                    "alertas_atendidas": alertas,
                    "miniatura_url": None,
                }
            )

    return {
        "maestro": {
            "id": maestro["id"],
            "nombre": maestro["nombre"],
            "oficio": maestro["oficio"],
            "es_ficticio": bool(maestro["es_ficticio"]),
        },
        "etiqueta": ETIQUETA,
        "aviso": AVISO,
        "trabajos": trabajos,
    }


def _titulo(tarea: str | None, resumen: str | None) -> str:
    if tarea and tarea.strip():
        texto = tarea.strip().rstrip(".")
        return texto[0].upper() + texto[1:]
    if resumen and resumen.strip():
        return resumen.split(".")[0].strip()
    return "Trabajo asistido"
