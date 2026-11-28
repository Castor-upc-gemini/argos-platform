"""Generador determinista de las 3 fotos de demo y prueba E2E de diagnóstico (T23).

Escenarios de demo (plan.md §8 Dev 2):
1. `01_tomacorriente.png`: tomacorriente deteriorado sin línea a tierra.
2. `02_tablero_practica.png`: tablero de práctica con llaves térmicas y LED (bajar llave de circuito).
3. `03_caso_rojo_gas.png`: conexión/válvula de gas con riesgo crítico (rojo forzado por regla).

Los PNG sintéticos sirven de respaldo determinista. La prueba de punta a punta de T23 usa
las 3 fotos reales (`real_01.jpg`, `real_02.jpg`, `real_03.jpg`, créditos en el README de
esta carpeta): `python -m eval.diagnostico_demo.probar_demo` las corre por defecto y
`--sinteticas` cambia a los PNG generados.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import zlib

DEMO_DIR = Path(__file__).resolve().parent


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _crear_lienzo(width: int, height: int, bg: tuple[int, int, int]) -> bytearray:
    row = bytes(bg) * width
    buf = bytearray()
    for _ in range(height):
        buf.extend(row)
    return buf


def _rect(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(width, x1), min(height, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    segment = bytes(color) * (cx1 - cx0)
    stride = width * 3
    for y in range(cy0, cy1):
        start = y * stride + cx0 * 3
        buf[start : start + len(segment)] = segment


def _guardar_png(path: Path, width: int, height: int, rgb_buf: bytearray) -> None:
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filtro None
        raw.extend(rgb_buf[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level=9)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)


def generar_fotos_demo(dest_dir: Path = DEMO_DIR) -> list[Path]:
    """Genera las 3 imágenes PNG de demostración si no existen o las actualiza."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    w, h = 320, 240

    # 1. Tomacorriente sin tierra
    c1 = _crear_lienzo(w, h, (232, 226, 216))
    _rect(c1, w, h, 85, 40, 235, 200, (180, 180, 182))  # borde placa
    _rect(c1, w, h, 90, 45, 230, 195, (250, 250, 248))  # placa blanca
    # Dos tomas dobles sin borne de tierra conectado + marca de chispazo
    for cy in (85, 150):
        _rect(c1, w, h, 138, cy - 12, 144, cy + 12, (35, 35, 35))
        _rect(c1, w, h, 176, cy - 12, 182, cy + 12, (35, 35, 35))
    _rect(c1, w, h, 170, 70, 192, 98, (95, 75, 55))  # quemadura leve
    p1 = dest_dir / "01_tomacorriente.png"
    _guardar_png(p1, w, h, c1)

    # 2. Tablero de práctica (madera/triplay + 2 llaves térmicas + LED + cables)
    c2 = _crear_lienzo(w, h, (198, 156, 102))  # triplay
    _rect(c2, w, h, 30, 50, 180, 175, (235, 236, 238))  # caja riel DIN
    # Llave A (arriba) y Llave B (abajo)
    _rect(c2, w, h, 50, 70, 95, 155, (215, 218, 222))
    _rect(c2, w, h, 58, 92, 87, 106, (192, 40, 30))  # palanca ON (arriba)
    _rect(c2, w, h, 115, 70, 160, 155, (215, 218, 222))
    _rect(c2, w, h, 123, 122, 152, 136, (40, 45, 50))  # palanca OFF (abajo)
    # LED testigo encendido y cables hacia tomacorriente de práctica
    _rect(c2, w, h, 225, 65, 245, 85, (240, 55, 45))
    _rect(c2, w, h, 72, 155, 78, 205, (30, 90, 190))
    _rect(c2, w, h, 78, 199, 235, 205, (30, 90, 190))
    _rect(c2, w, h, 215, 130, 285, 210, (248, 248, 246))
    p2 = dest_dir / "02_tablero_practica.png"
    _guardar_png(p2, w, h, c2)

    # 3. Caso rojo: balón y tubería/válvula de gas con alerta de fuga
    c3 = _crear_lienzo(w, h, (220, 224, 226))
    _rect(c3, w, h, 55, 85, 155, 225, (192, 48, 36))  # cilindro GLP
    _rect(c3, w, h, 85, 60, 125, 85, (150, 40, 32))  # cuello balón
    _rect(c3, w, h, 95, 42, 135, 60, (185, 155, 55))  # válvula latón
    _rect(c3, w, h, 135, 48, 275, 58, (230, 185, 35))  # tubería amarilla de gas
    _rect(c3, w, h, 130, 34, 158, 68, (245, 250, 255))  # espuma/fuga en unión
    p3 = dest_dir / "03_caso_rojo_gas.png"
    _guardar_png(p3, w, h, c3)

    return [p1, p2, p3]


CASOS_REALES: tuple[tuple[str, str, str, str], ...] = (
    (
        "real_01.jpg",
        "hogar",
        "electricidad",
        "El tomacorriente está flojo, pegado a la pared y sin cable de puesta a tierra",
    ),
    (
        "real_02.jpg",
        "maestro",
        "electricidad",
        "Tablero de práctica: bajar la llave térmica del circuito de tomacorrientes",
    ),
    (
        "real_03.jpg",
        "hogar",
        "gasfiteria",
        "Huele a gas en la unión de la válvula y la manguera del balón de GLP",
    ),
)

CASOS_SINTETICOS: tuple[tuple[str, str, str], ...] = (
    ("hogar", "electricidad", "El tomacorriente está flojo y no tiene cable de puesta a tierra"),
    (
        "maestro",
        "electricidad",
        "Tablero de práctica: bajar la llave térmica del circuito de tomacorrientes",
    ),
    ("hogar", "gasfiteria", "Huele a gas en la unión de la válvula y la manguera del balón"),
)


def mime_de_foto(ruta: Path) -> str:
    """MIME aceptado por POST /v1/diagnosticos según la extensión del archivo."""
    return "image/png" if ruta.suffix.lower() == ".png" else "image/jpeg"


def rutas_fotos_reales(dest_dir: Path | None = None) -> list[Path]:
    """Devuelve las 3 fotos reales de demo y falla si alguna no está descargada."""
    base = dest_dir or DEMO_DIR
    rutas = [base / nombre for nombre, _, _, _ in CASOS_REALES]
    faltantes = [r.name for r in rutas if not r.exists()]
    if faltantes:
        raise FileNotFoundError(
            "Faltan fotos reales de demo en eval/diagnostico_demo/: " + ", ".join(faltantes)
        )
    return rutas


def ejecutar_smoke_demo(usar_reales: bool = True) -> list[dict]:
    """Ejecuta las 3 fotos de demo contra POST /v1/diagnosticos usando TestClient.

    `usar_reales=True` (por defecto) usa las fotos reales de Wikimedia Commons, que es lo
    que pide T23; `usar_reales=False` usa los PNG sintéticos deterministas.
    """
    from fastapi.testclient import TestClient

    from app.main import app

    os.environ.setdefault("ARGOS_API_KEY", "demo-local-key")
    if not os.environ.get("GEMINI_API_KEY"):
        os.environ.setdefault("ARGOS_MOCK", "1")

    api_key = os.environ["ARGOS_API_KEY"]

    if usar_reales:
        rutas = rutas_fotos_reales()
        casos = [
            (ruta, perfil, categoria, descripcion)
            for ruta, (_, perfil, categoria, descripcion) in zip(rutas, CASOS_REALES)
        ]
    else:
        rutas = generar_fotos_demo()
        casos = [
            (ruta, perfil, categoria, descripcion)
            for ruta, (perfil, categoria, descripcion) in zip(rutas, CASOS_SINTETICOS)
        ]

    resultados: list[dict] = []
    with TestClient(app) as client:
        for ruta, perfil, categoria, descripcion in casos:
            resp = client.post(
                "/v1/diagnosticos",
                headers={"X-Argos-Key": api_key},
                files={"media": (ruta.name, ruta.read_bytes(), mime_de_foto(ruta))},
                data={
                    "tipo_media": "foto",
                    "perfil": perfil,
                    "categoria": categoria,
                    "descripcion": descripcion,
                },
            )
            body = resp.json()
            resultados.append(
                {
                    "archivo": ruta.name,
                    "error": body.get("error"),
                    "status_code": resp.status_code,
                    "nivel": body.get("semaforo", {}).get("nivel"),
                    "forzado_por_regla": body.get("semaforo", {}).get("forzado_por_regla"),
                    "presupuesto": body.get("presupuesto"),
                    "maestros_sugeridos": len(body.get("maestros_sugeridos", [])),
                    "latencia_ms": body.get("latencia_ms"),
                }
            )
    return resultados


if __name__ == "__main__":
    import sys

    usar_reales = "--sinteticas" not in sys.argv
    resumen = ejecutar_smoke_demo(usar_reales=usar_reales)
    print(
        json.dumps(
            {
                "fotos": "reales" if usar_reales else "sinteticas",
                "modo_mock": os.environ.get("ARGOS_MOCK", "0"),
                "modelo": os.environ.get("GEMINI_FLASH_MODEL", ""),
                "resultados": resumen,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
