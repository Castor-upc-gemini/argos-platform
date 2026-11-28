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
| `GEMINI_FLASH_MODEL` | Modelo Flash multimodal para diagnóstico, precios y vigía (ver *Modelos verificados* abajo) |
| `GEMINI_FLASH_FALLBACK_MODELS` | Modelos de respaldo, separados por coma, si el principal devuelve 429/503 |
| `GEMINI_LIVE_MODEL` | Modelo Live entregado a la app en `/v1/sesiones` |
| `GOOGLE_CLOUD_PROJECT` | Proyecto de Google Cloud (opcional, requerido para Vertex AI / Agent Engine) |
| `FILE_SEARCH_STORE_ID` | ID del File Search store con las normas del RNE (`EM.010`, `IS.010`, `E.070`) |
| `ARGOS_API_KEY` | Clave compartida enviada por la app en el header obligatorio `X-Argos-Key` |
| `ARGOS_MOCK` | `1` responde desde `fixtures/`; `0` usa los agentes reales con Gemini |

### 3.1 Modelos verificados (28 nov 2026)

El id del modelo no es intercambiable y cambia con la disponibilidad de la API. Comprobado
contra la clave del equipo ese día:

| Modelo | Resultado |
| --- | --- |
| `gemini-3-flash-preview` | ✅ responde; es el valor por defecto de `.env.example` |
| `gemini-flash-lite-latest` | ✅ responde |
| `gemini-3.8-flash`, `3.7`, `3.6`, `3.5`, `3.1-flash-lite`, `gemini-flash-latest` | ⚠️ `503 UNAVAILABLE` (alta demanda) |
| `gemini-2.5-flash` | ❌ `404`: retirado de la API |

**Respaldo automático:** `POST /v1/diagnosticos` recorre `GEMINI_FLASH_MODEL` y luego los
de `GEMINI_FLASH_FALLBACK_MODELS` (por defecto `gemini-3-flash-preview,gemini-flash-lite-latest`).
Si el principal devuelve 429/503, el diagnóstico sigue con el siguiente en vez de caerse, y
solo falla cuando todos están saturados. Los modelos disponibles se listan con:

```bash
python -c "from google import genai; import os; print([m.name for m in genai.Client(api_key=os.environ['GEMINI_API_KEY']).models.list() if 'flash' in m.name])"
```

El sub-agente de precios usa Google Search grounding y **consume una cuota aparte**: la
cuota de grounding se agota por clave (no por modelo), y entonces devuelve `429` y el
presupuesto cae al fallback (`nota: "Precio de ejemplo"`, sin `fuente_url`). Ese agente
corre con un solo intento y, tras un `429`, se cortocircuita 10 minutos
(`COOLDOWN_GROUNDING_S`) para no gastar el tiempo del diagnóstico en reintentos: medido el
28 nov 2026, los reintentos llevaban un diagnóstico de 16 s a 265 s.

### Por qué el precio se cotiza en dos pasos

Pedirle a Gemini un bloque JSON **suprime la atribución de fuentes**: busca, pero devuelve
`grounding_chunks` vacío (solo `search_entry_point`), y el presupuesto se quedaba siempre
sin `fuente_url`. Comprobado el 28 nov 2026: la misma consulta da 0 chunks pidiendo JSON y
3 chunks preguntando en prosa. Por eso `cotizar_materiales_con_grounding` hace:

1. **Paso fundamentado** (`precios_agent`, con `google_search`): pregunta en lenguaje
   natural y responde en prosa. De ahí salen las URLs reales de `grounding_chunks`. Si el
   turno vuelve sin fuentes, se reintenta una vez con una consulta más corta.
2. **Paso estructurado** (`precios_extractor_agent`, sin búsqueda, con `output_schema`):
   convierte ese informe en los rangos `precio_min` / `precio_max` en PEN.

Si cualquiera de los dos pasos falla, el presupuesto cae al fallback de T21. Nunca se
inventan URLs: solo se usan las de los metadatos de grounding.

### 4. Levantar el servidor

```bash
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
- Health check base: http://127.0.0.1:8000/health
- Health del contrato de la app: http://127.0.0.1:8000/v1/health (`{ "ok": true, "mock": false, "modelos": { "flash": ..., "live": ... } }`, sin `X-Argos-Key`)
- Documentación interactiva: http://127.0.0.1:8000/docs

Al arrancar se inicializa `argos.db` en SQLite (configurable con `DATABASE_PATH`) y se siembran los maestros ficticios rotulados como datos de demostración.

### 5. Correr los tests y el smoke test de demo

```bash
pytest -v
```

El smoke de demo se invoca como módulo (como script directo falla con
`ModuleNotFoundError: No module named 'app'`, porque la raíz del repo no entra al `sys.path`):

```bash
# 3 fotos reales contra Gemini (requiere GEMINI_API_KEY y ARGOS_MOCK=0)
python -m eval.diagnostico_demo.probar_demo

# los PNG sintéticos deterministas
python -m eval.diagnostico_demo.probar_demo --sinteticas
```

Sin `GEMINI_API_KEY` en el entorno, el smoke se fuerza a `ARGOS_MOCK=1` y responde desde
`fixtures/`.

Corridas reales del 28 nov 2026 con `gemini-3-flash-preview`: las 3 fotos devuelven `200` y
`real_03.jpg` (balón de GLP) sale **`rojo` forzado por la regla `gas`** con maestros
sugeridos. Latencia medida de punta a punta: **7–39 s por diagnóstico** (con la cuota de
grounding ya agotada y el cortocircuito activo). Antes del cortocircuito, el mismo caso
llegaba a 265 s porque el sub-agente de precios gastaba los reintentos del 429. Conviene
volver a medirla justo antes de la demo.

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
- `GET /v1/health` (sin `X-Argos-Key`):
  - Sonda de vida con los modelos en uso, en la forma que consume `checkHealth()` de la app.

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
  agents/reintentos.py       Politica de reintentos 429/503 y cadena de modelos
  db/init.py                 Inicialización de SQLite y semilla de maestros ficticios
argos_agent/                 Paquete de despliegue en Agent Engine (root_agent + verificador)
fixtures/                    diagnostico_amarillo.json, diagnostico_rojo.json, precios_demo.json
eval/diagnostico_demo/       3 fotos sintéticas + 3 fotos reales de demo y script E2E
data/                        CSV del MTPE y PDFs del RNE (no versionados)
tests/                       Suite pytest: 36 tests (reglas, endpoints, agentes ADK, maestros, health)
```

### Estado de las tools de norma y riesgo

`app/tools/consultar_norma.py` y `app/tools/riesgo_actividad.py` son **stubs** en esta
rama: lanzan `NotImplementedError` y el agente responde `encontrado: false`, nunca una
norma inventada. Las implementaciones reales (File Search del RNE y DuckDB sobre el CSV
del MTPE) están en `feature/dev3-datos-rag`, en `app/rag/file_search.py` y
`app/data/mtpe.py`.

El cableado del agente resuelve la tool al llamarla y prueba primero la ruta de dev3, así
que al integrar las dos ramas `normas` y `riesgo_estadistico` se llenan sin tocar
`diagnostico_agent.py`. Hasta entonces, una respuesta real sale con `normas: []` y
`riesgo_estadistico: null`.

---

## Despliegue en Agent Engine (T26)

**Desplegado.** Recurso en Vertex AI Agent Engine:

| Dato | Valor |
| --- | --- |
| Recurso | `projects/968389558606/locations/us-central1/reasoningEngines/556523582834868224` |
| Proyecto | `ge-upc-hack-02` |
| Región del recurso | `us-central1` |
| Modelo | `gemini-3.8-flash` (ubicación `global`) |

Probado en el Playground de Agent Engine con un caso de texto de gasfitería: devolvió
semáforo amarillo.

`argos_agent/` es el paquete que exige el CLI del ADK: expone `root_agent` construido con
`get_root_agent()`, la misma fábrica que usa el backend, y fija `GEMINI_FLASH_MODEL` y
`GOOGLE_CLOUD_LOCATION` antes de importarla.

### Volver a desplegar

Desde la raíz del repo, con `gcloud` instalado y autenticado en `ge-upc-hack-02`:

```bash
adk deploy agent_engine --project=ge-upc-hack-02 --region=us-central1 \
  --display_name="Argos" --agent_engine_id=556523582834868224 \
  --extra_packages=app --extra_packages=fixtures argos_agent
```

- `--agent_engine_id` actualiza el recurso existente en vez de crear otro.
- `--extra_packages=app --extra_packages=fixtures` son obligatorios: el agente importa
  `app.*` y el fallback de precios lee `fixtures/precios_demo.json`.
- El contenedor instala `argos_agent/requirements.txt`.
- El despliegue genera carpetas `argos_agent_tmp*/`, ignoradas por git.
- El esquema del agente no puede llevar las claves `gt`/`ge`/`lt`/`le`: Vertex las rechaza
  con `extra_forbidden`. Lo cubre
  `tests/test_reintentos.py::test_esquema_del_agente_sin_claves_que_vertex_rechaza`.

### Qué queda fuera del agente desplegado

Agent Engine ejecuta **solo el agente de diagnóstico**. Lo demás sigue en FastAPI y no está
dentro del recurso desplegado:

- `app/safety/rules.py`: el semáforo rojo forzado por gas, tablero general o altura se
  aplica después del modelo, en el backend. El agente desplegado **no** trae esa garantía.
- `GET /v1/maestros` y los `maestros_sugeridos` del caso rojo (SQLite).
- La cotización final: el presupuesto, el fallback de T21 y el cálculo del total.
- El endpoint `POST /v1/diagnosticos` con sus límites de tamaño y duración.
- `consultar_norma` y `riesgo_actividad` siguen **sin implementar** en esta rama (T29 y
  T32): el agente las tiene cableadas, pero devuelven `encontrado: false`, así que el
  recurso desplegado no cita normas del RNE ni cifras del MTPE.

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
