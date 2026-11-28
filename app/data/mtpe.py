"""Datos abiertos de accidentes de trabajo mortales del MTPE, con DuckDB.

Lo expone POST /v1/tools/riesgo_estadistico (plan seccion 7.3). Las cifras salen
del CSV, nunca de la memoria del modelo (regla 8 del plan).

Estructura real del archivo, verificada sobre el dataset (el `[VERIFICAR]` de la
seccion 7.3 queda resuelto asi):

  - Delimitador `|`, encoding latin-1.
  - Dos filas de preambulo antes de la cabecera: hay que saltarlas (skip=2).
  - Sin columna de conteo: cada fila es una notificacion, asi que contar filas.
  - Columnas: FECHA_CORTE, ANIOS, MES, ACTIVIDAD_ECONOMICA, REGION, SEXO,
    V_DESCATOCU (categoria ocupacional), V_DESFORMA (forma del accidente) y
    V_DESAGENTE (agente causante).

Las tres columnas que el plan necesitaba existen, asi que `desglose` SI se puede
llenar: V_DESFORMA es el tipo de accidente y V_DESAGENTE el agente causante.

Ojo con la calidad del dato: SEXO trae HOMBRE y MASCULINO como valores distintos,
y REGION separa LIMA de LIMA METROPOLITANA. No afecta a esta tool porque no
agrupa por esas columnas, pero no hay que fiarse de ellas sin normalizar.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

import duckdb

from app.config import settings

# Nombres ASCII para no arrastrar los acentos de la cabecera original a SQL.
COLUMNAS = [
    "fecha_corte",
    "anio",
    "mes",
    "actividad_economica",
    "region",
    "sexo",
    "categoria_ocupacional",
    "forma_accidente",
    "agente_causante",
]

FUENTE = (
    "Notificaciones de accidentes de trabajo mortales, MTPE, "
    "Plataforma Nacional de Datos Abiertos"
)
LICENCIA = "ODC-By 1.0"

# Terminos de busqueda por oficio. Los valores son los que aparecen de verdad en
# V_DESFORMA y V_DESAGENTE: "CONTACTO CON ELECTRICIDAD", "ELECTRICIDAD",
# "CABLEADO DE ELECTRICIDAD", "CAIDA DE PERSONAL DE ALTURA", etc.
SINONIMOS: dict[str, tuple[str, ...]] = {
    "electric": ("ELECTRIC",),
    "cable": ("ELECTRIC", "CABLEADO"),
    "tomacorriente": ("ELECTRIC",),
    "tablero": ("ELECTRIC",),
    "llave": ("ELECTRIC",),
    "cortocircuito": ("ELECTRIC",),
    "altura": ("ALTURA",),
    "andamio": ("ALTURA", "CAIDA"),
    "techo": ("ALTURA", "CAIDA"),
    "escalera": ("ALTURA", "CAIDA"),
    "caida": ("CAIDA",),
    "gas": ("GAS",),
    "gasfiter": ("GAS",),
    "tuberia": ("GAS",),
    "soldadura": ("SOLDADURA",),
    "soldar": ("SOLDADURA",),
    "maquina": ("MAQUINA",),
    "vehiculo": ("VEHICULO",),
    "atrapamiento": ("APRISIONAMIENTO", "ATRAPAMIENTO"),
}


class DatosNoDisponibles(RuntimeError):
    """El CSV del MTPE no esta en disco. Ver data/README.md."""


def normalizar(texto: str) -> str:
    """Mayusculas y sin acentos, para comparar contra los valores del CSV."""
    sin_tildes = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_tildes if not unicodedata.combining(c)).upper()


def terminos_de(actividad: str) -> list[str]:
    """Traduce la actividad en lenguaje natural a terminos presentes en el CSV."""
    texto = normalizar(actividad).lower()
    encontrados: list[str] = []
    for clave, terminos in SINONIMOS.items():
        if clave in texto:
            encontrados.extend(t for t in terminos if t not in encontrados)
    return encontrados


@lru_cache
def _conexion() -> duckdb.DuckDBPyConnection:
    """Carga el CSV una sola vez en una tabla en memoria."""
    ruta = Path(settings.mtpe_accidentes_csv)
    if not ruta.is_file():
        raise DatosNoDisponibles(
            f"No se encontro el CSV del MTPE en {ruta}. "
            "Descargarlo y colocarlo ahi (ver data/README.md)."
        )
    con = duckdb.connect()
    con.execute(
        """
        CREATE TABLE accidentes AS
        SELECT * FROM read_csv(
            ?, delim='|', header=true, skip=2,
            encoding='latin-1', all_varchar=true, names=?
        )
        WHERE anio IS NOT NULL AND trim(anio) <> ''
        """,
        [str(ruta).replace("\\", "/"), COLUMNAS],
    )
    return con


@lru_cache
def periodo() -> str:
    """Periodo real cubierto por el dataset, leido del archivo y no supuesto."""
    desde, hasta = _conexion().execute(
        "SELECT min(anio), max(anio) FROM accidentes"
    ).fetchone()
    return f"{desde} a {hasta}"


def riesgo_estadistico(actividad: str, sector: str | None = None) -> dict:
    """Devuelve las cifras de accidentes mortales relacionadas con una actividad.

    Args:
        actividad: Que se esta haciendo, por ejemplo "trabajo electrico en vivienda".
        sector: Opcional, para acotar por actividad economica, por ejemplo "construccion".

    Returns:
        El contrato de la seccion 7.3: actividad, periodo, total_accidentes_mortales,
        desglose[{categoria, casos}], fuente y licencia.

    Raises:
        DatosNoDisponibles: si el CSV no esta en disco.
    """
    con = _conexion()
    terminos = terminos_de(actividad)

    condiciones: list[str] = []
    params: list[str] = []

    if terminos:
        ors = []
        for t in terminos:
            ors.append(
                "(strip_accents(forma_accidente) ILIKE ?"
                " OR strip_accents(agente_causante) ILIKE ?)"
            )
            params.extend([f"%{t}%", f"%{t}%"])
        condiciones.append("(" + " OR ".join(ors) + ")")

    if sector:
        condiciones.append("strip_accents(actividad_economica) ILIKE ?")
        params.append(f"%{normalizar(sector)}%")

    # Sin terminos ni sector no hay con que filtrar: devolver el total del dataset
    # seria enganoso ("2172 muertes por pintar una pared"), asi que se dice que no
    # se encontro el dato en vez de dar una cifra que no corresponde (regla 8).
    if not terminos and not sector:
        return {
            "actividad": actividad,
            "periodo": periodo(),
            "total_accidentes_mortales": None,
            "desglose": [],
            "fuente": FUENTE,
            "licencia": LICENCIA,
            "nota": (
                "La actividad no se pudo asociar a ninguna categoria del dataset. "
                "No hay cifra que reportar: no asumir que el riesgo es cero."
            ),
        }

    donde = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""

    total = con.execute(
        f"SELECT count(*) FROM accidentes {donde}", params
    ).fetchone()[0]

    # Sin terminos reconocidos no se puede desglosar por forma de accidente sin
    # dar una cifra enganosa: se devuelven solo las cifras del sector.
    desglose: list[dict] = []
    if terminos:
        filas = con.execute(
            f"""
            SELECT forma_accidente, count(*) AS casos
            FROM accidentes {donde}
            GROUP BY forma_accidente
            ORDER BY casos DESC, forma_accidente
            """,
            params,
        ).fetchall()
        desglose = [{"categoria": f, "casos": c} for f, c in filas]

    respuesta = {
        "actividad": actividad,
        "periodo": periodo(),
        "total_accidentes_mortales": int(total),
        "desglose": desglose,
        "fuente": FUENTE,
        "licencia": LICENCIA,
    }

    # T35 (P1): solo tiene sentido con sector, ver nota mas abajo.
    if sector:
        extra = enfermedades_por_sector(sector)
        if extra:
            respuesta["enfermedades_ocupacionales"] = extra

    return respuesta


# --- T35 (P1): enfermedades ocupacionales como dato extra -------------------
#
# Es otro dataset del MTPE, con la misma forma pero 10 columnas: en vez de
# forma del accidente y agente causante trae TIPO_DE_ENFERMEDAD. 1246 registros.
#
# Importante: las enfermedades NO se pueden cruzar con la actividad concreta
# ("cambiar un tomacorriente"), porque el dataset no tiene forma ni agente. Solo
# se puede agrupar por ACTIVIDAD_ECONOMICA. Por eso este dato se entrega unicamente
# cuando viene `sector`; sin sector se devuelve None en vez de una cifra que no
# corresponde a lo que el usuario pregunto.

COLUMNAS_ENFERMEDADES = [
    "fecha_corte",
    "anio",
    "mes",
    "actividad_economica",
    "region",
    "sexo",
    "categoria_ocupacional",
    "tipo_enfermedad",
    "mes_hospitalizacion",
    "anio_hospitalizacion",
]

FUENTE_ENFERMEDADES = (
    "Notificaciones de enfermedades ocupacionales, MTPE, "
    "Plataforma Nacional de Datos Abiertos"
)


@lru_cache
def _conexion_enfermedades() -> duckdb.DuckDBPyConnection:
    ruta = Path(settings.mtpe_enfermedades_csv)
    if not ruta.is_file():
        raise DatosNoDisponibles(
            f"No se encontro el CSV de enfermedades del MTPE en {ruta}. "
            "Descargarlo y colocarlo ahi (ver data/README.md)."
        )
    con = duckdb.connect()
    con.execute(
        """
        CREATE TABLE enfermedades AS
        SELECT * FROM read_csv(
            ?, delim='|', header=true, skip=2,
            encoding='latin-1', all_varchar=true, names=?
        )
        WHERE anio IS NOT NULL AND trim(anio) <> ''
        """,
        [str(ruta).replace("\\", "/"), COLUMNAS_ENFERMEDADES],
    )
    return con


def enfermedades_por_sector(sector: str, tope: int = 5) -> dict | None:
    """Enfermedades ocupacionales notificadas en un sector economico (T35, P1).

    Devuelve None si el CSV no esta en disco: es un dato extra de P1 y nunca
    debe tumbar la respuesta principal de riesgo_estadistico.
    """
    try:
        con = _conexion_enfermedades()
    except DatosNoDisponibles:
        return None

    filas = con.execute(
        """
        SELECT tipo_enfermedad, count(*) AS casos
        FROM enfermedades
        WHERE strip_accents(actividad_economica) ILIKE ?
        GROUP BY tipo_enfermedad
        ORDER BY casos DESC, tipo_enfermedad
        """,
        [f"%{normalizar(sector)}%"],
    ).fetchall()
    if not filas:
        return None

    desde, hasta = con.execute(
        "SELECT min(anio), max(anio) FROM enfermedades"
    ).fetchone()
    return {
        "sector": sector,
        "periodo": f"{desde} a {hasta}",
        "total_casos": sum(c for _, c in filas),
        "desglose": [{"categoria": t, "casos": c} for t, c in filas[:tope]],
        "fuente": FUENTE_ENFERMEDADES,
        "licencia": LICENCIA,
    }
