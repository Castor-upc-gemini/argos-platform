# argos-platform

Backend de **Argos**: copiloto móvil multimodal de seguridad y obra para maestros de oficio (electricistas, gasfiteros, albañiles) y personas en el hogar, construido para la Hackathon **Build with Gemini · UPC 2026**.

El backend expone:

- **Diagnóstico y presupuesto multimodal (`POST /v1/diagnosticos`)** orquestado con **Google ADK (`google-adk`)** y **Gemini Flash** (foto, video corto o audio), con semáforo de seguridad, EPP, normas técnicas peruanas y rango de costos en soles (`PEN`).
- **Sub-agente de precios con Google Search grounding** (`app/agents/precios_agent.py`, envuelto como `AgentTool`) y fallback determinista sobre `fixtures/precios_demo.json`.
- **Reglas de seguridad no negociables en código** (`app/safety/rules.py`), ejecutadas siempre después del modelo para forzar semáforo rojo ante gas, intervención en tablero general o trabajo en altura sin protección.
- **Directorio de demostración de maestros cercanos (`GET /v1/maestros`)** sobre SQLite (`es_ficticio: true`, `datos_de_demostracion: true`).
- **Tools del Modo en Vivo y RAG sobre el RNE** (`app/tools/`), más consultas estadísticas sobre accidentes laborales del MTPE.

---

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

Variables soportadas en `.env` (nunca subir `.env` al repositorio):

| Variable | Uso |
| --- | --- |
| `GEMINI_API_KEY` | Clave de la API de Gemini |
| `GEMINI_FLASH_MODEL` | Modelo Flash multimodal para diagnóstico, precios y vigía (ej. `gemini-2.5-flash`) |
| `GEMINI_LIVE_MODEL` | Modelo Live entregado a la app en `/v1/sesiones` |
| `GOOGLE_CLOUD_PROJECT` | Proyecto de Google Cloud (opcional, requerido para Vertex AI / Agent Engine) |
| `FILE_SEARCH_STORE_ID` | ID del File Search store con las normas del RNE (`EM.010`, `IS.010`, `E.070`) |
| `ARGOS_API_KEY` | Clave compartida enviada por la app en el header obligatorio `X-Argos-Key` |
| `ARGOS_MOCK` | `1` responde desde `fixtures/`; `0` usa los agentes reales con Gemini |

### 4. Levantar el servidor

```bash
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
- Health check base: http://127.0.0.1:8000/health
- Documentación interactiva: http://127.0.0.1:8000/docs

Al arrancar se inicializa `argos.db` en SQLite (configurable con `DATABASE_PATH`) y se siembran los maestros ficticios rotulados como datos de demostración.

### 5. Correr los tests y el smoke test de demo

```bash
pytest -v
python eval/diagnostico_demo/probar_demo.py
```

---

## Endpoints de Diagnóstico y Maestros

Todos los endpoints `/v1/*` exigen el header `X-Argos-Key: <ARGOS_API_KEY>` y devuelven errores con el contrato `{ "error": { "codigo": "...", "mensaje": "..." } }`:

- `POST /v1/diagnosticos` (`multipart/form-data`):
  - `media`: `image/jpeg`, `image/png`, `video/mp4` (máx. 30 s y 20 MB) o `audio/m4a`.
  - `tipo_media`: `foto` | `video` | `audio`.
  - `perfil`: `hogar` | `maestro`.
  - `categoria` (opcional): `electricidad` | `gasfiteria` | `albanileria`.
  - `descripcion` (opcional): relato del usuario.
- `GET /v1/maestros?categoria=electricidad`:
  - Devuelve maestros ficticios desde SQLite con `datos_de_demostracion: true` y `es_ficticio: true`.

---

## Estructura del repositorio

```text
app/
  main.py                    FastAPI, CORS, lifespan SQLite y registro de routers
  config.py                  Settings con pydantic-settings (.env)
  routers/
    diagnosticos.py          POST /v1/diagnosticos (multipart, límites, mock y ADK real)
    maestros.py              GET /v1/maestros (SQLite, datos de demostración)
    live.py, pasaporte.py    Routers del Modo en Vivo y Pasaporte
  agents/
    diagnostico_agent.py     Agente raíz ADK multimodal + tools + punto de entrada Agent Engine
    precios_agent.py         Sub-agente ADK con Google Search grounding y AgentTool
    prompts/                 Prompts de sistema de diagnóstico y precios
  safety/
    rules.py                 Reglas deterministas post-modelo (semáforo rojo forzado)
  schemas/
    diagnostico.py           Modelos Pydantic del contrato §7 y §7.5
    maestros.py              Modelo Pydantic del contrato §7.6
  tools/                     consultar_norma, riesgo_actividad, registrar_paso, alerta_riesgo
  db/init.py                 Inicialización de SQLite y semilla de maestros ficticios
fixtures/                    diagnostico_amarillo.json, diagnostico_rojo.json, precios_demo.json
eval/diagnostico_demo/       3 fotos de demo (tomacorriente, tablero, gas) + script E2E
data/                        CSV del MTPE y PDFs del RNE (excluidos si pesan mucho)
tests/                       Suite pytest (reglas, endpoints, agentes ADK, maestros, health)
```

---

## Fuentes de datos y licencias

| Fuente | Uso | Licencia | Obligación |
| --- | --- | --- | --- |
| Notificaciones de accidentes de trabajo mortales 2012–2024 (MTPE, PNDA) | Tool `riesgo_estadistico` | ODC-By 1.0 | Citar la fuente oficial y mantener sus avisos |
| Enfermedades ocupacionales 2012–2024 (MTPE, PNDA) | Dato complementario (P1) | ODC-By 1.0 | Citar la fuente oficial y mantener sus avisos |
| ILOSTAT, Organización Internacional del Trabajo (OIT) | Cifras contextuales del pitch | CC BY 4.0 | Citar la fuente |
| Reglamento Nacional de Edificaciones (Normas EM.010, IS.010, E.070) | RAG (`consultar_norma`) | Texto oficial sin derecho de autor (D. Leg. 822, art. 9) | Respetar la literalidad del texto y citar la norma |

> **Aviso legal obligatorio en toda respuesta:** *"Herramienta de apoyo. No reemplaza a un profesional certificado."*

## Flujo de trabajo Git

- `main`: rama estable.
- `develop`: rama de integración; crear ramas `feature/*` desde aquí. Los commits, push y PR hacia `develop` los realiza el equipo humano antes del code freeze (sábado 13:00).
