"""Comprueba el agente de Agent Engine y muestra el comando de redespliegue (T26).

Uso:

    python -m argos_agent.verificar_despliegue

No despliega ni llama a la nube: carga `root_agent`, revisa que su esquema no tenga las
claves que Vertex rechaza y, si falta `gcloud` o el proyecto, lo dice.
"""

from __future__ import annotations

import os
import shutil
import sys

CMD_GCLOUD = "gcloud.cmd" if os.name == "nt" else "gcloud"

# Recurso desplegado el 28 nov 2026 y probado en el Playground (caso de gasfitería, amarillo).
RECURSO = (
    "projects/968389558606/locations/us-central1/reasoningEngines/556523582834868224"
)
PROYECTO = "ge-upc-hack-02"
REGION = "us-central1"
AGENT_ENGINE_ID = "556523582834868224"

COMANDO = (
    f"adk deploy agent_engine --project={PROYECTO} --region={REGION} "
    f'--display_name="Argos" --agent_engine_id={AGENT_ENGINE_ID} '
    "--extra_packages=app --extra_packages=fixtures argos_agent"
)

CLAVES_PROHIBIDAS = {"gt", "ge", "lt", "le"}


def _marca(ok: bool) -> str:
    return "OK  " if ok else "FALTA"


def _claves_no_soportadas(nodo: object, ruta: str = "") -> list[str]:
    """Busca recursivamente las claves de esquema que Agent Engine rechaza."""
    encontradas: list[str] = []
    if isinstance(nodo, dict):
        for clave, valor in nodo.items():
            ruta_hija = f"{ruta}.{clave}" if ruta else str(clave)
            if clave in CLAVES_PROHIBIDAS:
                encontradas.append(ruta_hija)
            encontradas.extend(_claves_no_soportadas(valor, ruta_hija))
    elif isinstance(nodo, list):
        for indice, valor in enumerate(nodo):
            encontradas.extend(_claves_no_soportadas(valor, f"{ruta}[{indice}]"))
    return encontradas


def verificar() -> list[tuple[str, bool, str]]:
    """Devuelve (requisito, cumplido, detalle) para cada condición del despliegue."""
    resultados: list[tuple[str, bool, str]] = []

    try:
        from argos_agent import agent

        resultados.append(
            (
                "paquete argos_agent con root_agent",
                True,
                f"{agent.root_agent.name} sobre {agent.root_agent.model}",
            )
        )
    except Exception as exc:  # pragma: no cover - depende del entorno
        resultados.append(
            ("paquete argos_agent con root_agent", False, f"{type(exc).__name__}: {exc}")
        )

    try:
        from app.schemas.diagnostico import DiagnosticoAgenteOutput

        malas = _claves_no_soportadas(DiagnosticoAgenteOutput.model_json_schema())
        resultados.append(
            (
                "esquema sin claves gt/ge/lt/le",
                not malas,
                "limpio" if not malas else f"Vertex rechazaría: {malas}",
            )
        )
    except Exception as exc:  # pragma: no cover
        resultados.append(
            ("esquema sin claves gt/ge/lt/le", False, f"{type(exc).__name__}: {exc}")
        )

    ruta_gcloud = shutil.which(CMD_GCLOUD)
    resultados.append(
        (
            f"{CMD_GCLOUD} en el PATH (solo para redesplegar)",
            ruta_gcloud is not None,
            ruta_gcloud or "instalar el Google Cloud SDK y correr `gcloud auth login`",
        )
    )

    proyecto = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    resultados.append(
        (
            "GOOGLE_CLOUD_PROJECT (solo para redesplegar)",
            bool(proyecto),
            proyecto or f"poner {PROYECTO} en .env",
        )
    )

    return resultados


def main() -> int:
    print("Agente desplegado en Agent Engine (T26):")
    print(f"  recurso : {RECURSO}")
    print(f"  proyecto: {PROYECTO} | region: {REGION}")
    print()
    print("Comprobaciones locales:")

    resultados = verificar()
    for requisito, ok, detalle in resultados:
        print(f"  [{_marca(ok)}] {requisito}: {detalle}")

    print()
    print("Comando de redespliegue (desde la raíz del repo):")
    print(f"  {COMANDO}")

    # Solo las dos primeras comprobaciones son bloqueantes: las otras hacen falta
    # únicamente para volver a desplegar, no para que el recurso actual siga en pie.
    criticas = [ok for _, ok, _ in resultados[:2]]
    return 0 if all(criticas) else 1


if __name__ == "__main__":
    sys.exit(main())
