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

| Ruta | Norma | Origen |
| --- | --- | --- |
| `rne/EM.010_Instalaciones_Electricas_Interiores.pdf` | EM.010 — 8 páginas | RNE |
| `rne/IS.010_Instalaciones_Sanitarias_DS_017-2012.pdf` | IS.010 — 37 páginas | RNE, DS N° 017-2012 |
| `rne/E.070_Albanileria.pdf` | E.070 — 36 páginas | [cdn.www.gob.pe](https://cdn.www.gob.pe/uploads/document/file/2366661/56%20E.070%20ALBA%C3%91ILERIA.pdf) |

> Los nombres **sin tildes ni espacios** no son capricho: el nombre del archivo
> viaja en una cabecera HTTP al subirlo al File Search store, y con acentos
> revienta con `UnicodeEncodeError` a media subida. El script avisa si lo
> detecta, pero mejor no llegar ahí.
>
> Las tres normas las aprueba el **Decreto Supremo 011-2006-VIVIENDA** (el RNE
> completo). Procedencia de E.070 y por qué no se usó la propuesta de SENCICO
> de 2019: `docs/normas_verificadas.md`.

- Texto oficial sin derecho de autor (D. Leg. 822, art. 9). Se respeta el texto
  literal y se cita la fuente.
- Los carga `app/rag/ingest_normas.py` al File Search store de Gemini; el id del
  store va en la variable de entorno del `.env`.
- La tool `consultar_norma` devuelve el **pasaje literal** recuperado, nunca una
  paráfrasis del modelo (plan §7.3).

## Pendiente

- Anotar la URL de descarga de EM.010 e IS.010 y revisar su vigencia: hay una
  EM.010 actualizada por la RM 083-2019-VIVIENDA y una modificatoria de IS.010
  (RM 0107-2025-VIVIENDA, dotaciones de agua fria). Detalle en
  `docs/normas_verificadas.md`, seccion "Vigencia de EM.010 e IS.010".
- Queda por confirmar la edición de E.070 contra el RNE compilado del MVCS, que
  bloquea descargas automáticas y hay que abrir en un navegador. Ver
  `docs/normas_verificadas.md`.
