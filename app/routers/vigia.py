"""Vigia de peligro (T08, plan seccion 7.4).

La app manda 1 cuadro/s mientras el Modo en Vivo esta activo. Gemini Flash SOLO
describe lo que ve en un JSON con forma fija; la decision de alarmar la toma
app/safety/vigia.py, que es codigo. Esa separacion es el punto: la alerta no
depende de que el modelo Live decida hablar, ni de que Flash opine que hay
peligro. Flash observa, el codigo decide.

Con ARGOS_MOCK=1 se responde desde fixtures/vigia_alto.json sin llamar a Gemini
(T13), para poder ensayar la demo sin red ni cuota.
"""

from __future__ import annotations

import base64
import binascii
import json
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from google import genai
from google.genai import types

from app.config import settings
from app.data.db import ahora_iso, conexion, nuevo_id
from app.safety.vigia import Deteccion, evaluar
from app.schemas.vigia import DeteccionSalida, FrameRequest, FrameResponse

router = APIRouter(prefix="/v1/vigia", tags=["vigia"])

FIXTURE_ALTO = Path("fixtures/vigia_alto.json")

INSTRUCCION = """\
Eres un observador de seguridad electrica. Miras UN cuadro de video de un
tablero electrico de practica y describes lo que ves. No opinas, no aconsejas,
no decides si hay peligro: solo reportas.

Campos:
- llave_estado: la posicion de la llave termomagnetica (breaker) del circuito.
  arriba = palanca hacia arriba, circuito ENERGIZADO.
  abajo = palanca hacia abajo, circuito CORTADO.
  no_visible = no se ve la llave o no se distingue su posicion.
- mano_cerca_cables: hay una mano, dedo o herramienta sostenida a menos de un
  palmo de conductores, bornes o partes metalicas con posible tension.
- objeto_metalico_cerca: hay un objeto metalico sin aislamiento (destornillador
  sin mango aislado, alicate, varilla, anillo, reloj) cerca de esas partes.
- confianza: que tan seguro estas de la lectura, de 0 a 1. Si la imagen esta
  borrosa, oscura o el tablero se ve parcial, baja la confianza. Es preferible
  una confianza baja y honesta que una alta inventada.
"""

ESQUEMA_DETECCION = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "llave_estado": types.Schema(
            type=types.Type.STRING, enum=["arriba", "abajo", "no_visible"]
        ),
        "mano_cerca_cables": types.Schema(type=types.Type.BOOLEAN),
        "objeto_metalico_cerca": types.Schema(type=types.Type.BOOLEAN),
        "confianza": types.Schema(type=types.Type.NUMBER),
    },
    required=["llave_estado", "mano_cerca_cables", "objeto_metalico_cerca", "confianza"],
)


def _error(codigo: str, mensaje: str, http: int) -> HTTPException:
    return HTTPException(status_code=http, detail={"error": {"codigo": codigo, "mensaje": mensaje}})


def deteccion_mock() -> Deteccion:
    """Deteccion de la fixture (T13), para ensayar sin red."""
    if FIXTURE_ALTO.exists():
        datos = json.loads(FIXTURE_ALTO.read_text(encoding="utf-8"))["deteccion"]
        return Deteccion(**datos)
    return Deteccion("arriba", True, False, 0.9)


def detectar(frame_jpeg: bytes) -> Deteccion:
    """Pide a Gemini Flash que describa el cuadro. No decide nada."""
    if not settings.gemini_api_key:
        raise _error("GEMINI_NO_CONFIGURADO", "Falta GEMINI_API_KEY en el .env", 503)
    cliente = genai.Client(api_key=settings.gemini_api_key)
    try:
        respuesta = cliente.models.generate_content(
            model=settings.gemini_flash_model,
            contents=[types.Part.from_bytes(data=frame_jpeg, mime_type="image/jpeg")],
            config=types.GenerateContentConfig(
                system_instruction=INSTRUCCION,
                response_mime_type="application/json",
                response_schema=ESQUEMA_DETECCION,
                # A 1 cuadro/s no hay tiempo para que razone: se le pide mirar, no pensar.
                thinking_config=types.ThinkingConfig(thinking_budget=0),
                # Si en T12 (prueba con el tablero real) la latencia molesta, la
                # primera perilla que girar es:
                #     media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW
                # Aqui no se deja puesta porque no se pudo medir su efecto sin un
                # cuadro real, y bajar resolucion puede costar ver la palanca.
            ),
        )
    except Exception as e:  # cuota, red, modelo caido
        raise _error("VIGIA_NO_DISPONIBLE", f"Gemini no respondio: {type(e).__name__}", 503) from e

    try:
        datos = json.loads(respuesta.text)
    except (json.JSONDecodeError, TypeError) as e:
        raise _error("VIGIA_RESPUESTA_INVALIDA", "Gemini no devolvio JSON valido", 502) from e

    return Deteccion(
        llave_estado=str(datos.get("llave_estado", "no_visible")),
        mano_cerca_cables=bool(datos.get("mano_cerca_cables", False)),
        objeto_metalico_cerca=bool(datos.get("objeto_metalico_cerca", False)),
        confianza=float(datos.get("confianza", 0.0)),
    )


def _registrar_alerta(sesion_id: str, nivel: str, motivo: str, ts: str | None) -> None:
    """Deja la alerta del vigia en la base para el Pasaporte.

    Si falla, se traga el error a proposito: avisar al maestro importa mas que
    el registro, y este endpoint corre una vez por segundo.
    """
    try:
        with conexion() as con:
            existe = con.execute(
                "SELECT 1 FROM sesiones WHERE id = ?", (sesion_id,)
            ).fetchone()
            if existe:
                con.execute(
                    "INSERT INTO alertas (id, sesion_id, nivel, motivo, origen, ts)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (nuevo_id("ale"), sesion_id, nivel, motivo, "vigia", ts or ahora_iso()),
                )
    except Exception:  # noqa: BLE001
        pass


@router.post("/frame", response_model=FrameResponse)
def analizar_frame(peticion: FrameRequest) -> FrameResponse:
    """Analiza un cuadro y decide, en codigo, si corresponde un ALTO."""
    inicio = time.perf_counter()

    if settings.argos_mock:
        deteccion = deteccion_mock()
    else:
        try:
            crudo = base64.b64decode(peticion.frame_jpeg_base64, validate=True)
        except (binascii.Error, ValueError) as e:
            raise _error(
                "FRAME_INVALIDO",
                "frame_jpeg_base64 no es base64 valido",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from e
        deteccion = detectar(crudo)

    veredicto = evaluar(deteccion, peticion.sesion_id)

    if veredicto.alerta:
        _registrar_alerta(peticion.sesion_id, veredicto.nivel, veredicto.motivo, peticion.ts)

    return FrameResponse(
        alerta=veredicto.alerta,
        nivel=veredicto.nivel,
        motivo=veredicto.motivo,
        deteccion=DeteccionSalida(
            llave_estado=deteccion.llave_estado,
            mano_cerca_cables=deteccion.mano_cerca_cables,
            objeto_metalico_cerca=deteccion.objeto_metalico_cerca,
            confianza=deteccion.confianza,
        ),
        latencia_ms=int((time.perf_counter() - inicio) * 1000),
    )
