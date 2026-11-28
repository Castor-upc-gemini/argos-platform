"""Mide el RAG de consultar_norma contra el set de eval/normas_preguntas.jsonl (T34).

Uso:  py -m eval.evaluar_rag [--verboso]

Comprueba tres cosas por pregunta:
  1. Si debe encontrar, que `encontrado` sea True.
  2. Que el pasaje recuperado venga de la norma esperada.
  3. Que el pasaje contenga la `pista`: el dato concreto que la pregunta busca.

Y para las negativas, que `encontrado` sea False: que el RAG diga "no se"
en vez de traer un pasaje cualquiera (regla 8 del plan).

Un caso puede traer ademas `prohibido`: textos que NO pueden aparecer en el
pasaje. Sirve para las preguntas cuya respuesta no esta en el RNE: da igual si
el buscador trae contexto util, lo que no puede hacer es devolver una cifra que
la norma no contiene. Con `debe_encontrar: null` solo se revisa lo prohibido.

Nota: la recuperacion NO es determinista. La misma consulta puede traer pasajes
distintos entre corridas. Por eso los casos se afirman sobre el contenido del
pasaje y no sobre cuantos vinieron.
"""

from __future__ import annotations

import json
import sys
import unicodedata
from pathlib import Path

from app.rag.file_search import consultar_norma

SET = Path(__file__).parent / "normas_preguntas.jsonl"


def normalizar(texto: str) -> str:
    desarmado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in desarmado if not unicodedata.combining(c)).upper()


def main(verboso: bool = False) -> int:
    casos = [json.loads(l) for l in SET.read_text(encoding="utf-8").splitlines() if l.strip()]
    aciertos = 0
    fallos: list[str] = []

    for caso in casos:
        r = consultar_norma(caso["pregunta"])
        encontrado = r["encontrado"]
        resultados = r["resultados"]
        ms = r["latencia_ms"]

        prohibidos = caso.get("prohibido") or []
        texto_todo = normalizar(" ".join(x["pasaje"] for x in resultados))
        colado = [s for s in prohibidos if normalizar(s) in texto_todo]

        if caso["debe_encontrar"] is None:
            ok = not colado
            detalle = (
                f"{len(resultados)} pasajes, sin cifra inventada"
                if ok
                else f"DEVOLVIO LO PROHIBIDO: {colado}"
            )
        elif colado:
            ok = False
            detalle = f"DEVOLVIO LO PROHIBIDO: {colado}"
        elif not caso["debe_encontrar"]:
            ok = not encontrado
            detalle = "no trajo nada (correcto)" if ok else f"FALSO POSITIVO: {len(resultados)} pasajes"
        elif not encontrado:
            ok, detalle = False, "no encontro nada"
        else:
            codigos = {x["codigo"] for x in resultados}
            texto = normalizar(" ".join(x["pasaje"] for x in resultados))
            norma_ok = caso["norma_esperada"] in codigos
            pista_ok = caso["pista"] is None or normalizar(caso["pista"]) in texto
            ok = norma_ok and pista_ok
            if ok:
                detalle = f"{len(resultados)} pasajes de {', '.join(sorted(codigos))}"
            else:
                faltan = []
                if not norma_ok:
                    faltan.append(f"esperaba {caso['norma_esperada']}, trajo {sorted(codigos)}")
                if not pista_ok:
                    faltan.append(f"sin la pista {caso['pista']!r}")
                detalle = "; ".join(faltan)

        aciertos += ok
        marca = "OK  " if ok else "FALLA"
        print(f"  {marca} {caso['id']:6} {ms:6d}ms  {caso['pregunta'][:52]:52} {detalle}")
        if not ok:
            fallos.append(caso["id"])
        if verboso and resultados:
            print(f"         -> {resultados[0]['pasaje'][:140]}")

    total = len(casos)
    print(f"\n  {aciertos}/{total} aciertos ({100 * aciertos // total}%)")
    if fallos:
        print(f"  fallan: {', '.join(fallos)}")
    return 0 if aciertos == total else 1


if __name__ == "__main__":
    raise SystemExit(main("--verboso" in sys.argv))
