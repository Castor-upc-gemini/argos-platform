# Vigía: latencia medida (T08)

Medido el 28/11/2026 contra la API real, con `gemini-3.8-flash` y
`thinking_budget=0`.

| Medición | Valor |
|---|---|
| Mediana de 3 llamadas | **3607 ms** |
| Rango | 3207 – 3975 ms |
| Lo que supone el contrato (§7.4) | ~1200 ms |

> Medido con un JPEG de 1×1 píxel, así que esto es **el piso**: el tiempo del
> modelo sin imagen que procesar. Con un cuadro real de ~768 px será igual o
> más.

## Qué significa para la demo

La app manda **1 cuadro por segundo** (§7.4). Con ~3,6 s de ida y vuelta, el
vigía no puede responder cuadro a cuadro: para cuando contesta el primero, ya se
enviaron tres más.

Esto **no rompe nada de lo construido** — el endpoint cumple el contrato — pero
condiciona dos cosas:

1. **T10 (bucle de 1 cuadro/s en la app)** no debe bloquear esperando la
   respuesta, ni encolar un cuadro por segundo indefinidamente. Lo razonable es
   una sola petición en vuelo: si la anterior no volvió, se descarta el cuadro
   nuevo en vez de acumularlo.
2. **La alerta llega con ~3,6 s de retraso.** Para una mano acercándose a
   conductores con tensión, eso es tarde. Por eso el vigía es la *segunda* red:
   la primera es el modelo Live, que ve el mismo cuadro en streaming y reacciona
   antes.

## Alternativas probadas

| Opción | Resultado |
|---|---|
| `gemini-flash-lite-latest` | No disponible con la clave actual |
| `gemini-2.5-flash-lite` | No disponible con la clave actual |
| `MEDIA_RESOLUTION_LOW` | **Sin concluir.** Con una imagen de 1×1 no hay nada que reducir; la diferencia medida fue ruido de red |

## Para T12 (prueba con el tablero real)

Primera perilla que girar si la latencia molesta: `media_resolution` en
`MEDIA_RESOLUTION_LOW` dentro de `detectar()` en `app/routers/vigia.py`. Está
anotada ahí mismo. Hay que medirla **con un cuadro real**, porque reducir
resolución puede costar distinguir si la palanca está arriba o abajo, que es
justo lo que el vigía necesita ver.

Para ensayar sin depender de la red ni de la cuota: `ARGOS_MOCK=1`, que responde
desde `fixtures/vigia_alto.json` (T13).
