"""Agente raíz de Argos expuesto como `root_agent` para Agent Engine (T26).

`adk deploy agent_engine argos_agent` exige un paquete con una variable de módulo
`root_agent`. Se construye con la misma fábrica que usa el backend
(`app.agents.diagnostico_agent.get_root_agent`) para que lo desplegado y lo servido por
FastAPI no se separen.

Las dos variables de entorno se fijan **antes** de importar el agente porque se leen al
construirlo: en Agent Engine el modelo es `gemini-3.8-flash` y su ubicación es `global`.
"""

import os

os.environ["GEMINI_FLASH_MODEL"] = "gemini-3.8-flash"
os.environ["GOOGLE_CLOUD_LOCATION"] = "global"

from app.agents.diagnostico_agent import get_root_agent  # noqa: E402

root_agent = get_root_agent()
