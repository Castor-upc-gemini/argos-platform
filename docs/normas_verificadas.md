# Normas verificadas (T30)

Lo que **de verdad dice** cada norma que tenemos, leido del PDF oficial.
Plan regla 8: nunca citar normas de memoria. Esta es la fuente para el guion de
la demo, para el prompt del sistema y para el set de evaluacion del RAG (T34).

---

## EM.010 · Instalaciones Electricas Interiores

8 paginas, 11 articulos. **4 de las 8 paginas son la tabla de iluminancias.**

### Hallazgo que afecta a la demo

**La EM.010 NO contiene requisitos tecnicos de puesta a tierra ni seccion minima
de cable.** Es una norma de *proyecto*: dice que hay que cumplir el **Codigo
Nacional de Electricidad (CNE)** y define que debe contener un proyecto
(memoria, planos, calculo de iluminacion, evaluacion de demanda).

Las reglas concretas que la demo quiere citar — puesta a tierra, seccion del
conductor, altura de tomacorrientes — viven en el **CNE - Utilizacion**, que la
EM.010 solo referencia. Si el File Search store solo tiene EM.010, la tool
`consultar_norma` no va a encontrar ese pasaje.

### Pasajes citables que SI existen

**Articulo 1 - Generalidades** (el mas util para Argos, cita literal):

> "Las instalaciones electricas interiores deben ajustarse a lo establecido en
> el Codigo Nacional de Electricidad, siendo obligatorio el cumplimiento de
> todas sus prescripciones, especialmente las reglas de proteccion contra el
> riesgo electrico."

**Articulo 1** tambien enumera que comprende la instalacion interior, y ahi si
aparecen los sistemas de puesta a tierra:

> "En terminos generales comprende a las acometidas, los alimentadores,
> subalimentadores, tableros, sub-tableros, circuitos derivados, sistemas de
> proteccion y control, sistemas de medicion y registro, sistemas de puesta a
> tierra y otros."

**Articulo 2 - Alcance:** aplica a viviendas, y "en general en cualquier
instalacion interior en todo el territorio de la Republica".

**Articulo 3 + Tabla de Iluminancias:** valores en lux por ambiente. Para
viviendas, entre otros: cocinas (areas de trabajo) 500 lux, cocinas general
300 lux, banos general 100 lux, banos area de espejo 500 lux, dormitorios
general 50 lux, salas general 100 lux.

**Articulo 9 - Instalaciones provisionales:** deben "garantizar la seguridad de
las personas" y retirarse al concluir la actividad.

### Que hacer con esto

Dos caminos, hay que elegir uno antes de T28:

1. **Agregar el CNE - Utilizacion al File Search store.** Es el documento que
   tiene las reglas que la demo quiere citar. Es mas pesado que las normas del
   RNE pero es la fuente correcta.
2. **Cambiar lo que cita la demo.** En vez del pasaje de puesta a tierra, citar
   el Articulo 1: que el CNE es de cumplimiento obligatorio, "especialmente las
   reglas de proteccion contra el riesgo electrico". Encaja con el discurso de
   Argos y es verificable al 100% con lo que ya tenemos.

El camino 2 no cuesta nada y no depende de conseguir otro PDF.

---

## IS.010 · Instalaciones Sanitarias para Edificaciones

37 paginas. DS N 017-2012. Pendiente de leer en detalle.

## E.070 · Albanileria

Descargada y cargada al store (T27). Procedencia y por que es la vigente: ver
[E.070 Albanileria: procedencia](#e070-albanileria-procedencia-t27) mas abajo.

---

## Vigencia de EM.010 e IS.010 (T27)

E.070 tiene su procedencia anotada; EM.010 e IS.010 no. Al buscar de donde
salen aparecieron dos modificatorias que **hay que contrastar con nuestros PDF**
antes de citar cifras en la demo. Son pistas de busqueda, no se leyeron los
textos completos (gob.pe y El Peruano devuelven HTTP 418 a las descargas
automaticas, igual que el RNE compilado):

| Norma | Copia encontrada en gob.pe | Modificatoria posterior |
|---|---|---|
| EM.010 | Municipalidad de Santa Maria del Mar, coleccion RNE, PDF de ~242 KB fechado jul. 2016: `gob.pe/institucion/munisantamariadelmar/informes-publicaciones/2619718-em-010-instalaciones-electricas-interiores` | **RM 083-2019-VIVIENDA** aprueba una EM.010 actualizada. Si nuestro PDF de 8 paginas es la de 2006, el Articulo 1 citado arriba puede haber cambiado de redaccion. |
| IS.010 | Misma coleccion, PDF de ~567 KB fechado jul. 2016: `gob.pe/institucion/munisantamariadelmar/informes-publicaciones/2619716-is-010-instalaciones-sanitarias-para-edificaciones-ds-n-017-2012` | **RM 0107-2025-VIVIENDA** (11/04/2025) modifica el literal a) del numeral 2.2 *Dotaciones* (capitulo 2, Agua Fria). Las dotaciones del PDF de 2012 **no son las vigentes**: no citarlas en la demo sin la modificatoria. |

Lo que falta, y lo tiene que hacer una persona en un navegador:

1. Confirmar que nuestros `data/rne/EM.010_*.pdf` e `IS.010_*.pdf` son los de
   esas paginas (o anotar de donde salieron) y llevar la URL a `data/README.md`.
2. Bajar la EM.010 de la RM 083-2019-VIVIENDA y compararla con la nuestra. Si
   cambia, reemplazar el PDF y correr `py -m app.rag.ingest_normas` (es
   idempotente por codigo de norma).
3. Para IS.010: o se agrega la RM 0107-2025 al store, o la demo no cita
   dotaciones de agua fria.

---

## Medicion del RAG (T34)

Corrido con `py -m eval.evaluar_rag` contra el store real.

**23/23 aciertos (100%)** tras sumar E.070, latencia media ~6 s por consulta
(minimo 4,4 s, maximo 10 s con `gemini-3.8-flash` y `thinking_budget=0`).

- 10 preguntas de EM.010: todas devuelven pasajes de EM.010 con el dato buscado.
- 5 preguntas de IS.010: idem.
- 2 negativas ("precio del dolar", "campeonato peruano"): no traen nada, que es
  lo correcto. El RAG dice que no sabe en vez de inventar.
- 5 preguntas de E.070 (alcance, diametro de tubo en muro, picado de muros,
  resistencia al fuego, albanileria armada): todas con su pasaje.
- 1 caso de limitacion (`lim01`): la seccion minima del conductor.

### Sobre `lim01` y la no determinacion del buscador

Al principio este caso exigia que el RAG **no trajera nada**, y pasaba. Despues
de subir E.070 empezo a traer dos pasajes de EM.010 (no de E.070: es
variabilidad del buscador, la misma consulta devuelve cosas distintas entre
corridas).

Mirando lo que devuelve, el caso estaba mal planteado: los pasajes son el
articulo 6 de EM.010, que dice que el diseno electrico se hace *de acuerdo con
el Codigo Nacional de Electricidad*. **No contienen ninguna seccion de
conductor**: dicen donde vive la regla, que es la respuesta honesta.

El riesgo real no es que el buscador traiga contexto util, es que devuelva una
cifra que la norma no contiene. Asi que el caso ahora comprueba eso: puede traer
los pasajes que quiera, pero el texto no puede contener `mm2`, `mm2` ni `AWG`.
Se afirma sobre el contenido, no sobre cuantos pasajes vinieron.

---

## E.070 Albanileria: procedencia (T27)

Conseguida el 28/11/2026 desde el CDN del Estado peruano:
`cdn.www.gob.pe/uploads/document/file/2366661/56 E.070 ALBANILERIA.pdf`
(36 paginas, 641 KB). Guardada como `data/rne/E.070_Albanileria.pdf`.

**Aprobada por Decreto Supremo 011-2006-VIVIENDA** (23/05/2006), el DS que
aprueba las 66 normas tecnicas del RNE. Ojo: es un Decreto Supremo, no una
Resolucion Ministerial.

### Por que esta es la vigente y no el borrador

Circula tambien una "Propuesta de Norma E.070" de SENCICO (2019, 65 paginas,
alojada en cip.org.pe). **Esa no se uso.** Son documentos distintos:

| | gob.pe (la que se subio) | CIP (descartada) |
|---|---|---|
| Portada | `NORMA E.070 ALBANILERIA` | `Propuesta de... 2019` |
| Paginas | 36 | 65 |
| Estructura | Capitulos 1-10, articulos correlativos | Reescrita en `PARTE A` / `PARTE B` |
| Indice de formulas | Si | No |

No se encontro ninguna modificatoria posterior a 2006, y la propuesta de SENCICO
sigue siendo propuesta.

### Lo que NO se pudo verificar

El PDF no lleva dentro el numero de decreto ni la fecha, cosa normal en un
capitulo extraido del RNE compilado, pero significa que el archivo por si solo
no prueba su edicion. La comprobacion que falta es abrir el RNE completo del
MVCS en un navegador
(`ww3.vivienda.gob.pe/ejes/vivienda-y-urbanismo/documentos/Reglamento Nacional de Edificaciones.pdf`)
y comparar el capitulo E.070. Ese sitio devuelve HTTP 418 a las descargas
automaticas, asi que tiene que hacerlo una persona.

Dicho eso: el dominio es del Estado, el documento no se declara borrador en
ninguna parte y nada de lo encontrado lo contradice.
