# argos-platform

Backend de **Argos**: una app móvil que guía por voz y cámara a gasfiteros, electricistas
y albañiles usando la Gemini Live API.

El backend expondrá:

- las **tools** que el modelo llama en vivo (`app/tools/`),
- un **RAG** sobre el Reglamento Nacional de Edificaciones con File Search,
- consultas a los **datos abiertos de accidentes del MTPE** (DuckDB/pandas),
- un **equipo de agentes ADK** que diagnostica un problema a partir de una foto (`app/agents/`).

## Requisitos

- Python 3.11 o superior
- Git

## Puesta en marcha

### 1. Crear y activar el entorno virtual

```bash
python -m venv .venv
```

Activarlo:

| Sistema | Comando |
| --- | --- |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (Git Bash) | `source .venv/Scripts/activate` |
| macOS / Linux | `source .venv/bin/activate` |

> En PowerShell, si sale un error de ejecución de scripts:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 3. Configurar variables de entorno

```bash
cp .env.example .env
```

Y completar `GEMINI_API_KEY`, `GOOGLE_CLOUD_PROJECT` y `FILE_SEARCH_STORE_ID`.
El servidor arranca aunque estén vacías.

### 4. Levantar el servidor

```bash
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
- Health check: http://127.0.0.1:8000/health
- Documentación interactiva: http://127.0.0.1:8000/docs

Al arrancar se crea un SQLite vacío (`argos.db`, configurable con `DATABASE_PATH`).

### 5. Correr los tests

```bash
pytest
```

## Estructura

```
app/
  main.py          FastAPI, CORS y GET /health
  config.py        settings (lee .env)
  routers/         live, diagnostico, pasaporte, maestros (endpoints por definir)
  agents/          orquestador + agentes diagnostico, seguridad, presupuesto, conexion
  tools/           consultar_norma, riesgo_actividad, registrar_paso, alerta_riesgo
  schemas/         modelos Pydantic (por definir)
  db/init.py       crea el SQLite al arrancar
data/              CSV del MTPE y PDFs del RNE (ver data/README.md)
tests/
```

## Flujo de trabajo

- `main`: rama estable.
- `develop`: rama de integración; crear ramas de feature desde aquí.
