"""Carga los PDF del RNE al File Search store de Gemini (T28, plan seccion 7.7).

Lee los PDF de settings.rne_pdf_dir (data/rne/, no versionado) y los sube a un
File Search store. Al terminar imprime el id que hay que poner en
FILE_SEARCH_STORE del .env.

Es idempotente: si ya existe un store con el mismo display_name lo reutiliza y
solo sube los PDF que falten.

Uso:
    py -m app.rag.ingest_normas              # crea o reutiliza el store
    py -m app.rag.ingest_normas --recrear    # borra el store y lo vuelve a armar
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from google import genai

from app.config import settings

NOMBRE_STORE = "argos-normas-rne"

# Metadatos por norma: se adjuntan a cada documento para que consultar_norma
# pueda devolver el codigo y el titulo reales y no inferirlos del nombre del PDF.
NORMAS = {
    "EM.010": {
        "codigo": "RNE EM.010",
        "titulo": "Instalaciones Electricas Interiores",
        "fuente": "Reglamento Nacional de Edificaciones, Norma EM.010",
    },
    "IS.010": {
        "codigo": "RNE IS.010",
        "titulo": "Instalaciones Sanitarias para Edificaciones",
        "fuente": "Reglamento Nacional de Edificaciones, Norma IS.010 (DS N 017-2012)",
    },
    "E.070": {
        "codigo": "RNE E.070",
        "titulo": "Albanileria",
        "fuente": "Reglamento Nacional de Edificaciones, Norma E.070",
    },
}


def codigo_de_nombre(nombre: str) -> str | None:
    """Deduce el codigo de norma a partir del nombre del archivo."""
    for prefijo in NORMAS:
        if nombre.upper().startswith(prefijo):
            return prefijo
    return None


def codigo_de(pdf: Path) -> str | None:
    return codigo_de_nombre(pdf.name)


def cliente() -> genai.Client:
    if not settings.gemini_api_key:
        raise SystemExit("Falta GEMINI_API_KEY en el .env")
    return genai.Client(api_key=settings.gemini_api_key)


def obtener_store(c: genai.Client, recrear: bool = False):
    """Devuelve el store de Argos, creandolo si hace falta."""
    existentes = [s for s in c.file_search_stores.list() if s.display_name == NOMBRE_STORE]
    if existentes and recrear:
        print(f"  borrando store anterior {existentes[0].name}")
        c.file_search_stores.delete(name=existentes[0].name, config={"force": True})
        existentes = []
    if existentes:
        print(f"  reutilizando store {existentes[0].name}")
        return existentes[0]
    store = c.file_search_stores.create(config={"display_name": NOMBRE_STORE})
    print(f"  store creado {store.name}")
    return store


def documentos_ya_subidos(c: genai.Client, store) -> set[str]:
    try:
        return {
            d.display_name
            for d in c.file_search_stores.documents.list(parent=store.name)
            if d.display_name
        }
    except Exception:
        return set()


def codigos_ya_subidos(c: genai.Client, store) -> set[str]:
    """Que normas hay ya en el store, por su codigo y no por el nombre del archivo.

    Comparar nombres de archivo era fragil: el mismo EM.010 puede llamarse
    'EM.010 Instalaciones Electricas.pdf' en una maquina y
    'EM.010_Instalaciones_Electricas_Interiores.pdf' en otra, y el script
    intentaba subirlo de nuevo. Lo que no se puede duplicar es la norma.
    """
    return {
        codigo
        for nombre in documentos_ya_subidos(c, store)
        if (codigo := codigo_de_nombre(nombre)) is not None
    }


def main(recrear: bool = False) -> None:
    carpeta = Path(settings.rne_pdf_dir)
    pdfs = sorted(carpeta.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(
            f"No hay PDF en {carpeta}. Descargarlos y colocarlos ahi (ver data/README.md)."
        )

    c = cliente()
    print("File Search store:")
    store = obtener_store(c, recrear)
    ya = codigos_ya_subidos(c, store)

    print(f"\nPDF encontrados en {carpeta}: {len(pdfs)}")
    for pdf in pdfs:
        codigo = codigo_de(pdf)
        if codigo is None:
            print(f"  ? {pdf.name}: no reconozco la norma, lo salto")
            print("    (el nombre del archivo tiene que empezar con EM.010, IS.010 o E.070)")
            continue
        if codigo in ya:
            print(f"  = {codigo}: ya estaba subido, lo salto")
            continue
        # El nombre del archivo viaja en una cabecera HTTP: con tildes revienta
        # con UnicodeEncodeError a media subida. Mejor decirlo que estrellarse.
        if not pdf.name.isascii():
            print(f"  ! {codigo}: el nombre '{pdf.name}' tiene tildes o caracteres raros.")
            print("    Renombralo sin tildes ni espacios antes de subirlo, por ejemplo:")
            print(f"    {codigo}_{NORMAS[codigo]['titulo'].replace(' ', '_')}.pdf")
            continue
        meta = NORMAS[codigo]
        print(f"  + {codigo}: subiendo {pdf.name} ({pdf.stat().st_size // 1024} KB)...")
        op = c.file_search_stores.upload_to_file_search_store(
            file_search_store_name=store.name,
            file=str(pdf),
            config={
                "display_name": pdf.name,
                "custom_metadata": [
                    {"key": "codigo", "string_value": meta["codigo"]},
                    {"key": "titulo", "string_value": meta["titulo"]},
                    {"key": "fuente", "string_value": meta["fuente"]},
                ],
            },
        )
        espera = 0
        while not op.done and espera < 180:
            time.sleep(3)
            espera += 3
            op = c.operations.get(op)
        print(f"    {'listo' if op.done else 'SIGUE PROCESANDO'} tras {espera}s")

    faltan = [k for k in NORMAS if not any(codigo_de(p) == k for p in pdfs)]
    if faltan:
        print(f"\n  AVISO: no estan en {carpeta}: {', '.join(faltan)}")

    print("\n" + "=" * 60)
    print("Poner esta linea en el .env:")
    print(f"FILE_SEARCH_STORE={store.name}")
    print("=" * 60)


if __name__ == "__main__":
    main(recrear="--recrear" in sys.argv)
