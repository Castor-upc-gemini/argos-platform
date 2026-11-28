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

Y completar al menos `GEMINI_API_KEY`, `GEMINI_FLASH_MODEL` y `ARGOS_API_KEY`.
Los nombres son los de la seccion 5 del plan maestro.
El servidor arranca aunque estén vacías.

### 4. Levantar el servidor

```bash
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
- Health check: http://127.0.0.1:8000/v1/health
- Documentación interactiva: http://127.0.0.1:8000/docs

Al arrancar se crea un SQLite vacío (`argos.db`, configurable con `DATABASE_PATH`).

### 5. Correr los tests

```bash
pytest
```

## Estructura

```
app/
  main.py          FastAPI, CORS, montaje de /v1 y X-Argos-Key
  config.py        settings (seccion 5 del plan maestro)
  seguridad_api.py verificacion del header X-Argos-Key
  routers/         health sesiones tools vigia diagnosticos pasaporte maestros
  agents/          diagnostico_agent precios_agent prompts/
  rag/             file_search.py ingest_normas.py  (RAG sobre el RNE)
  data/            mtpe.py (DuckDB)  db.py (SQLite)
  safety/          rules.py vigia.py  REGLAS EN CODIGO, seccion 4 del plan
  schemas/         modelos Pydantic del contrato de la seccion 7
fixtures/          respuestas que se usan con ARGOS_MOCK=1
eval/              set de evaluacion del RAG y del vigia
data/              CSV del MTPE y PDF del RNE (ver data/README.md, no se versiona)
tests/
```

## Flujo de trabajo

- `main`: rama estable.
- `develop`: rama de integración; crear ramas de feature desde aquí.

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
`/v1/health` por dentro y por fuera, e imprime la URL publica que hay que poner
en `API_BASE_URL` de la app Flutter.

> La URL cambia en cada arranque con el plan gratuito de ngrok, asi que esto se
> corre **una sola vez el dia de la demo** y recien ahi se fija en la app.
> El panel con el trafico queda en http://127.0.0.1:4040

## Medir el RAG

```bash
py -m eval.evaluar_rag
```

Corre las 18 preguntas de `eval/normas_preguntas.jsonl` contra el File Search
store y comprueba que cada una traiga el pasaje de la norma esperada, y que las
preguntas que no son de normas no traigan nada. Resultados y limitaciones
conocidas en `docs/normas_verificadas.md`.
