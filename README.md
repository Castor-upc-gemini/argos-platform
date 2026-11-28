# argos-platform

Backend de **Argos**: copiloto móvil multimodal de seguridad y obra para maestros de oficio (electricistas, gasfiteros, albañiles) y personas en el hogar, construido para la Hackathon **Build with Gemini · UPC 2026**.

El backend expone:

- **Diagnóstico y presupuesto multimodal (`POST /v1/diagnosticos`)** orquestado con **Google ADK (`google-adk`)** y **Gemini Flash** (foto, video corto o audio), con semáforo de seguridad, EPP, normas técnicas peruanas y rango de costos en soles (`PEN`).
- **Sub-agente de precios con Google Search grounding** (`app/agents/precios_agent.py`, envuelto como `AgentTool`) y fallback determinista sobre `fixtures/precios_demo.json`.
- **Reglas de seguridad no negociables en código** (`app/safety/rules.py`), ejecutadas siempre después del modelo para forzar semáforo rojo ante gas, intervención en tablero general o trabajo en altura sin protección.
- **Directorio de demostración de maestros cercanos (`GET /v1/maestros`)** sobre SQLite (`es_ficticio: true`, `datos_de_demostracion: true`).
- **Tools del Modo en Vivo y RAG sobre el RNE** (`app/rag/`, `app/routers/tools.py`), más consultas estadísticas sobre accidentes laborales del MTPE (`app/data/mtpe.py`).

---

## Requisitos

- Python 3.11 o superior
- Git

## Puesta en marcha

### 1. Crear y activar el entorno virtual

```bash
py -m venv .venv
```

> En Windows el lanzador es `py`. El comando `python` suele ser el stub de la
> Microsoft Store y no crea el entorno.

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
| `GEMINI_RAG_MODEL` | Modelo que ejecuta la búsqueda del RAG de normas; vacío usa el Flash |
| `FILE_SEARCH_STORE` | ID del File Search store con las normas del RNE (`EM.010`, `IS.010`, `E.070`); lo imprime `python -m app.rag.ingest_normas` |
| `MTPE_ACCIDENTES_CSV`, `MTPE_ENFERMEDADES_CSV`, `RNE_PDF_DIR` | Rutas de los datos crudos (ver `data/README.md`); no se versionan |
| `DATABASE_PATH` | Archivo SQLite local (por defecto `argos.db`) |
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

**Modelos Live** (los que acepta `bidiGenerateContent`; probados abriendo una sesión real
con las 4 declaraciones de tools del Modo en Vivo y un frame de cámara):

| Modelo | Resultado |
| --- | --- |
| `gemini-3.1-flash-live-preview` | ✅ primer audio en **4,7 s**; es el valor del `.env` |
| `gemini-3.8-live` | ✅ funciona, pero 9,0 s al primer audio |
| `gemini-2.5-flash-native-audio-latest` | ✅ funciona (audio nativo) |

Los tres exigen `response_modalities: ["AUDIO"]`: con `TEXT` cierran la sesión con
`1007 ... combination of response modalities (TEXT) is not supported`.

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

Hay que completar al menos `GEMINI_API_KEY`, `GEMINI_FLASH_MODEL` y `ARGOS_API_KEY`. Los
nombres son los de la sección 5 del plan maestro y el servidor arranca aunque estén
vacías, pero entonces el diagnóstico solo responde con `ARGOS_MOCK=1`.

### 4. Levantar el servidor

```bash
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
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
  main.py                    FastAPI, CORS, lifespan de SQLite y montaje de /v1
  config.py                  Settings de pydantic-settings (sección 5 del plan)
  seguridad_api.py           Verificación del header X-Argos-Key
  routers/
    health.py                GET /v1/health (sin clave)
    diagnosticos.py          POST /v1/diagnosticos (multipart, límites, mock y ADK real)
    maestros.py              GET /v1/maestros (SQLite, datos de demostración)
    sesiones.py, vigia.py    Modo en Vivo y vigía de seguridad
    tools.py, pasaporte.py   Tools de registro y pasaporte del maestro
  agents/
    diagnostico_agent.py     Agente raíz ADK multimodal + cableado de tools
    precios_agent.py         Sub-agente ADK con Google Search grounding y extractor
    reintentos.py            Política de reintentos 429/503 y cadena de modelos
    prompts/                 Prompts de sistema (diagnóstico, precios, Live)
  rag/
    file_search.py           consultar_norma sobre el File Search del RNE
    ingest_normas.py         Carga los PDF del RNE y crea el store
  data/
    mtpe.py                  riesgo_estadistico y enfermedades (DuckDB sobre el CSV)
    db.py                    SQLite: sesiones, pasos y alertas
    maestros.py              SQLite: tabla y semilla de maestros ficticios
  safety/
    rules.py                 Reglas deterministas post-modelo (semáforo rojo forzado)
    vigia.py                 Regla ALTO del vigía con enfriamiento
  schemas/                   Modelos Pydantic del contrato de la sección 7
argos_agent/                 Paquete de despliegue en Agent Engine (root_agent + verificador)
fixtures/                    Respuestas que se usan con ARGOS_MOCK=1
eval/                        Smoke de demo, set de evaluación del RAG y del vigía
data/                        CSV del MTPE y PDF del RNE (ver data/README.md, no se versiona)
tests/                       Suite pytest: 102 tests
```

### Estado de las tools de norma y riesgo (T17)

Ya integradas con las implementaciones reales:

| Tool | Implementación | Qué hace falta para que responda |
| --- | --- | --- |
| `consultar_norma` | `app/rag/file_search.py` | `FILE_SEARCH_STORE` en el `.env`. El store del equipo ya está creado: `fileSearchStores/argosnormasrne-knln90jvzot7`, con EM.010 e IS.010 activos. Para rearmarlo: `python -m app.rag.ingest_normas` |
| `riesgo_estadistico` | `app/data/mtpe.py` | Los CSV del MTPE en `data/mtpe/` (ver `data/README.md`) |

Verificado de punta a punta el 28 nov 2026 con una foto real (`POST /v1/diagnosticos`,
`ARGOS_MOCK=0`): la respuesta trae **5 pasajes literales de EM.010** y **165 accidentes
mortales 2012-2024** con su fuente y licencia, en 28,4 s. Falta `E.070 Albañilería` en
`data/rne/` (T27), así que las consultas de albañilería todavía no tienen pasaje.

El agente resuelve cada tool al llamarla y les pasa `codigo_norma` y `sector` como
parámetros propios. Si falta el store o faltan los CSV, la tool devuelve
`encontrado: false` y el diagnóstico sale con `normas: []` o `riesgo_estadistico: null`:
**nunca se inventa una norma ni una cifra**, y un fallo de la tool no tumba la respuesta.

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

## Flujo de trabajo Git

- `main`: rama estable.
- `develop`: rama de integración; crear ramas `feature/*` desde aquí. Los commits, push y PR hacia `develop` los hace el equipo humano antes del code freeze.

## Fuentes y licencias

Todos los datos que usa Argos tienen licencia explicita. **No se usa nada con
licencia NC ni sin licencia clara** (plan seccion 10).

| Fuente | Donde se usa | Licencia | Que obliga |
| --- | --- | --- | --- |
| Notificaciones de accidentes de trabajo mortales 2012-2024, MTPE | Tool `riesgo_estadistico` (`app/data/mtpe.py`) | **ODC-By 1.0** | Citar la fuente y no borrar sus avisos |
| Notificaciones de enfermedades ocupacionales 2012-2024, MTPE | Dato extra de la misma tool (P1) | **ODC-By 1.0** | Idem |
| Reglamento Nacional de Edificaciones: EM.010, IS.010, E.070 | RAG de `consultar_norma` (`app/rag/`) | Texto oficial, **sin derecho de autor** (D. Leg. 822, art. 9) | Respetar el texto literal y citar la norma |
| ILOSTAT, OIT | Solo cifras del pitch | **CC BY 4.0** | Citar la fuente |

Ambos datasets del MTPE salen de la Plataforma Nacional de Datos Abiertos. Los
archivos no se versionan: ver `data/README.md` para las rutas que espera el codigo.

> **Aviso legal obligatorio en toda respuesta:** *"Herramienta de apoyo. No reemplaza a un profesional certificado."*

### Como se cita en la respuesta de la API

Cada tool devuelve su procedencia, para que la app pueda mostrarla y el modelo
no tenga que recordarla:

- `riesgo_estadistico` devuelve `fuente` y `licencia` en cada respuesta, y el
  `periodo` se calcula leyendo el archivo, no se asume.
- `consultar_norma` devuelve el `pasaje` **literal** del fragmento recuperado mas
  `codigo`, `titulo`, `fuente` y `documento`. Si no hay fragmento devuelve
  `encontrado: false`: la IA debe decir que no encontro la norma, nunca inventarla.

### Datos personales

No se suben a Gemini datos personales reales de terceros. Los maestros, resenas
y precios de la demo son ficticios y van rotulados como "Dato de ejemplo" o
"Datos de demostracion" (plan seccion 4, regla 4).

### Cifras verificadas

Contadas sobre el CSV del MTPE, no de memoria (regla 8 del plan):

- **115 accidentes de trabajo mortales por contacto con electricidad** entre 2012
  y 2024. Son dos etiquetas distintas del dataset para lo mismo: "CONTACTO CON
  ELECTRICIDAD" (99) y "CONTACTO CON LA CORRIENTE ELECTRICA" (16).
- **246 muertes por caida de personal de altura** en el mismo periodo.

Lo que dice cada norma esta verificado contra el PDF oficial en
`docs/normas_verificadas.md`.

## Exponer el backend para la demo

```bash
bash scripts/exponer.sh
```

Levanta uvicorn en el puerto 8000, abre el tunel de ngrok, comprueba
`/v1/health` por dentro y por fuera (y avisa si los modelos salen vacios),
prueba una ruta protegida con la `ARGOS_API_KEY` del `.env`, e imprime la URL
publica y el `flutter run` completo para la app:

```bash
flutter run \
  --dart-define=API_BASE_URL=https://<subdominio>.ngrok-free.dev \
  --dart-define=ARGOS_API_KEY=<la misma del .env> \
  --dart-define=USE_MOCK=false
```

`API_BASE_URL` va **sin** `/v1`: la app lo agrega sola. Si no se pasa
`ARGOS_API_KEY`, la app usa su valor por defecto y el backend responde 401.
Requiere ngrok con authtoken (`ngrok config add-authtoken <token>`).

> La URL cambia en cada arranque con el plan gratuito de ngrok, asi que esto se
> corre **una sola vez el dia de la demo** y recien ahi se fija en la app.
> El panel con el trafico queda en http://127.0.0.1:4040

## Pasaporte del Maestro

`GET /v1/pasaporte/{maestro_id}` arma el portafolio con las sesiones **cerradas**
del maestro: una entrada por sesion con su tarea, fecha de cierre, normas
consultadas y alertas atendidas. Siempre lleva la etiqueta *"Portafolio de
preparacion para certificacion MTPE"* y el aviso de que no es evidencia oficial.

- `POST /v1/sesiones` acepta `maestro_id` opcional. Si no viene y el perfil es
  `maestro`, la sesion se anota al maestro demo `mae_demo_elec_01`; las del
  perfil `hogar` no entran a ningun pasaporte.
- `mae_demo` (el id que pide la app por defecto) es alias de `mae_demo_elec_01`.

## Medir el RAG

```bash
py -m eval.evaluar_rag
```

Corre las 18 preguntas de `eval/normas_preguntas.jsonl` contra el File Search
store y comprueba que cada una traiga el pasaje de la norma esperada, y que las
preguntas que no son de normas no traigan nada. Resultados y limitaciones
conocidas en `docs/normas_verificadas.md`.
