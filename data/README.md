# data/

Datos crudos que usa el backend. **Nada de esta carpeta se sube al repo**: el
`.gitignore` ignora todo lo que entre aquí salvo este README y los `.gitkeep`.
Cada dev descarga los archivos y los coloca en estas mismas rutas.

```
data/
  mtpe/   CSV de datos abiertos del MTPE (tool riesgo_estadistico, DuckDB)
  rne/    PDF del Reglamento Nacional de Edificaciones (RAG con File Search)
```

## mtpe/ · Datos abiertos del Ministerio de Trabajo

Cada descarga del portal trae tres archivos: el CSV, el diccionario de datos
(columnas y valores válidos) y los metadatos.

| Ruta | Contenido |
| --- | --- |
| `mtpe/accidentesTrabajoMortales/Dataset__Noti_AT_Mort_SAT_0.csv` | Notificaciones de accidentes de trabajo mortales |
| `mtpe/accidentesTrabajoMortales/Diccionario_Noti_AT_Mort_SAT_MTPE_0.xlsx` | Diccionario de datos: **leerlo antes de escribir la consulta** |
| `mtpe/accidentesTrabajoMortales/Metadatos_Noti_AT_Mort_SAT_MTPE_0.docx` | Metadatos y avisos de la fuente |
| `mtpe/enfermedadesOcupacionales/Dataset__Noti_Enfer_Ocup_SAT_0.csv` | Notificaciones de enfermedades ocupacionales |
| `mtpe/enfermedadesOcupacionales/Diccionario_Noti_Enfer_Ocup_SAT_MTPE_0.xlsx` | Diccionario de datos |
| `mtpe/enfermedadesOcupacionales/Metadatos_Noti_Enfer_Ocup_SAT_MTPE_0.docx` | Metadatos y avisos de la fuente |

- Fuente: MTPE, Plataforma Nacional de Datos Abiertos. Licencia **ODC-By 1.0**:
  hay que citar la fuente y no borrar sus avisos (plan §10).
- Los accidentes mortales alimentan la tool `riesgo_estadistico` (P0).
  Las enfermedades ocupacionales son el dato extra de P1.
- `[VERIFICAR]` Las columnas reales (tipo de accidente, agente causante, actividad
  económica) salen del diccionario, no de suposiciones. Si no hay columna que
  distinga el tipo de accidente, la tool solo da cifras por sector y `desglose`
  va vacío (plan §7.3).

## rne/ · Reglamento Nacional de Edificaciones

| Ruta | Norma |
| --- | --- |
| `rne/EM.010 Instalaciones Eléctricas Interiores.pdf` | EM.010 — 8 páginas |
| `rne/IS.010 Instalaciones Sanitarias para Edificaciones DS N° 017-2012.pdf` | IS.010 — 37 páginas |
| — | **E.070 Albañilería: FALTA descargarla** |

- Texto oficial sin derecho de autor (D. Leg. 822, art. 9). Se respeta el texto
  literal y se cita la fuente.
- Los carga `app/rag/ingest_normas.py` al File Search store de Gemini; el id del
  store va en la variable de entorno del `.env`.
- La tool `consultar_norma` devuelve el **pasaje literal** recuperado, nunca una
  paráfrasis del modelo (plan §7.3).

## Pendiente

- Descargar **E.070 Albañilería** y dejarla en `rne/`.
- Anotar aquí la URL exacta de descarga de cada archivo, para que el equipo pueda
  rehacer la carpeta desde cero.
